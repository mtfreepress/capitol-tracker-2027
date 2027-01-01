"""Direct GETs only. No redirects, ambient proxies, disk caching or response logging."""

import json
import os
import ssl
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import ip_address
from time import sleep
from urllib.parse import quote, urlencode, urlsplit

from .models import TranscriptError

CONFLICTS = {"context_changed", "unresolved_bounds", "transcript_not_ready", "attribution_changed"}
ERRORS = {
    400: "integration_error",
    401: "credentials",
    403: "credentials",
    404: "unavailable",
    405: "integration_error",
    503: "temporary_unavailability",
}


def loopback(host):
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def _distinct(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError
    return result


class Transport:
    def __init__(self, base: str, token: str):
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise TranscriptError("credentials")
        try:
            url = urlsplit(base)
            host, port = url.hostname, url.port
        except ValueError:
            raise TranscriptError("configuration") from None
        if (
            not host
            or port == 0
            or url.username is not None
            or url.query
            or url.fragment
            or not base.endswith("/v1")
            or "%" in host
            or "\\" in base
            or any(c.isspace() for c in base)
            or not base.isascii()
            or not base.isprintable()
            or not (url.scheme == "https" or (url.scheme == "http" and loopback(host)))
        ):
            raise TranscriptError("configuration")
        self._url, self._token = url, token
        self._tls = ssl.create_default_context() if url.scheme == "https" else None
        self.requests = 0

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("TRANSCRIPT_API_BASE_URL", ""), os.environ.get("TRANSCRIPT_API_TOKEN", ""))

    def _get(self, target, etag):
        url = self._url
        if self._tls:
            conn = HTTPSConnection(url.hostname, url.port or 443, timeout=10, context=self._tls)
        else:
            conn = HTTPConnection(url.hostname, url.port or 80, timeout=10)
        headers = {
            "Authorization": "Bearer " + self._token,
            "Accept": "application/json",
            "Cache-Control": "no-store",
        }
        if etag:
            headers["If-None-Match"] = etag
        self.requests += 1
        try:
            conn.request("GET", target, headers=headers)
            with conn.getresponse() as response:
                status = response.status
                raw = response.read() if status in (200, 409) else b""
                return status, raw, response.getheader("ETag")
        finally:
            conn.close()

    def get(self, parts, params=None, *, revalidate=False):
        target = self._url.path + "/" + "/".join(quote(str(p), safe="") for p in parts)
        if params:
            target += "?" + urlencode(params)
        body = etag = None
        # A conditional probe holds one exact response only for this call.
        for conditional in range(2 if revalidate else 1):
            for attempt in range(3):
                try:
                    status, raw, tag = self._get(target, etag)
                except ssl.SSLCertVerificationError:
                    raise TranscriptError("tls_verification") from None
                except (OSError, HTTPException):
                    status = 503
                if status != 503:
                    break
                if attempt == 2:
                    raise TranscriptError("temporary_unavailability", 503)
                sleep(0.2 * 2**attempt)
            if status == 304 and conditional and etag and (tag is None or tag == etag):
                return body
            if status not in (200, 409):
                raise TranscriptError(ERRORS.get(status, "unexpected_status"), status)
            try:
                body = json.loads(raw.decode("utf-8"), object_pairs_hook=_distinct)
            except (ValueError, RecursionError):
                raise TranscriptError("invalid_response", status) from None
            if not isinstance(body, dict):
                raise TranscriptError("invalid_response", status)
            if status == 409:
                code = body.get("error")
                raise TranscriptError(
                    code if isinstance(code, str) and code in CONFLICTS else "conflict", 409
                )
            if revalidate and (conditional or not tag or not tag.isprintable()):
                raise TranscriptError("etag_not_confirmed", status)
            etag = tag
        return body
