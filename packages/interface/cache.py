from __future__ import annotations

import hashlib
import atexit
import json
import os
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CacheRecord:
    key: str
    path: str
    sha256: str
    bytes: int
    fetched_at: str
    changed_at: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    source_url: str | None = None


class HttpArtifactCache:
    """Persistent conditional-HTTP cache for source API artifacts."""

    def __init__(self, root: Path):
        self.reconcile = os.environ.get("CAPITOL_ACQUISITION_MODE") == "reconcile"
        self.root = root
        self.objects = root / "objects"
        self.index_path = root / "index.json"
        self.objects.mkdir(parents=True, exist_ok=True)
        self._index = self._read_index()
        self._lock = threading.RLock()
        self.metrics = {"requests": 0, "downloadedBytes": 0, "notModified": 0, "staleFallbacks": 0}
        self._metrics_path = os.environ.get("CAPITOL_HTTP_METRICS")
        if self._metrics_path:
            atexit.register(self._write_metrics)

    def _write_metrics(self) -> None:
        with Path(self._metrics_path).open("a", encoding="utf-8") as output:
            output.write(json.dumps(self.metrics, sort_keys=True) + "\n")

    def _count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self.metrics[name] += amount

    def fetch_json(
        self,
        key: str,
        url: str,
        *,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = 60,
        attempts: int = 4,
    ) -> tuple[Any, bool]:
        if attempts < 1:
            raise ValueError("attempts must be at least one")
        body = None
        request_headers = {
            "Accept": "application/json",
            "User-Agent": "MTFP-Legislative-Scraper/2.0 (+https://montanafreepress.org/contact/)",
            **(headers or {}),
        }
        if payload is not None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            request_headers["Content-Type"] = "application/json"

        with self._lock:
            previous = self._index.get(key)
        if previous and not self.reconcile and previous.get("etag"):
            request_headers["If-None-Match"] = previous["etag"]
        if previous and not self.reconcile and previous.get("last_modified"):
            request_headers["If-Modified-Since"] = previous["last_modified"]

        last_error: BaseException | None = None
        for attempt in range(1, attempts + 1):
            delay = min(2 ** (attempt - 1), 8)
            request = urllib.request.Request(
                url,
                data=body,
                method=method,
                headers=request_headers,
            )
            try:
                self._count("requests")
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read()
                    self._count("downloadedBytes", len(raw))
                    # Do not replace the last good object with an HTML error page
                    # or a truncated JSON response returned with HTTP 200.
                    value = json.loads(raw)
                    record = self._store(
                        key,
                        raw,
                        source_url=url,
                        etag=response.headers.get("ETag"),
                        last_modified=response.headers.get("Last-Modified"),
                    )
                    return value, not previous or record.sha256 != previous["sha256"]
            except urllib.error.HTTPError as error:
                error.close()
                if error.code == 304 and previous and not self.reconcile:
                    self._count("notModified")
                    return self.read_json(key), False
                if error.code < 500 and error.code != 429:
                    raise
                retry_after = (error.headers or {}).get("Retry-After", "")
                if retry_after.isdecimal():
                    delay = max(1, int(retry_after))
                    if delay > 60:
                        raise RuntimeError("Upstream requested a long rate-limit delay; stopping rather than polling sooner")
                last_error = error
            except (TimeoutError, urllib.error.URLError) as error:
                last_error = error

            if attempt < attempts:
                time.sleep(delay)

        if previous and not self.reconcile:
            self._count("staleFallbacks")
            return self.read_json(key), False
        raise RuntimeError(f"request failed after {attempts} attempts: {url}: {last_error}")

    def retain_keys(self, prefix: str, keep: set[str]) -> int:
        """Drop obsolete query indices after a complete validated bulk acquisition."""
        with self._lock:
            obsolete = [key for key in self._index if key.startswith(prefix) and key not in keep]
            for key in obsolete:
                del self._index[key]
            if obsolete:
                self._write_index()
            return len(obsolete)

    def put_json(self, key: str, value: Any, *, source_url: str | None = None) -> CacheRecord:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return self._store(key, raw, source_url=source_url)

    def read_json(self, key: str) -> Any:
        with self._lock:
            record = self._index[key]
        return json.loads((self.root / record["path"]).read_text(encoding="utf-8"))

    def _store(
        self,
        key: str,
        raw: bytes,
        *,
        source_url: str | None,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> CacheRecord:
        digest = hashlib.sha256(raw).hexdigest()
        object_path = self.objects / f"{digest}.json"
        with self._lock:
            if not object_path.exists():
                self._atomic_write(object_path, raw)

            record = CacheRecord(
                key=key,
                path=str(object_path.relative_to(self.root)),
                sha256=digest,
                bytes=len(raw),
                # Persist provenance of the content, not validation-time noise.
                # Request counts/bytes are recorded separately in run metrics.
                fetched_at=(self._index[key]["fetched_at"] if key in self._index and self._index[key]["sha256"] == digest
                            else datetime.now(timezone.utc).isoformat()),
                changed_at=(
                    self._index[key].get("changed_at") or self._index[key]["fetched_at"]
                    if key in self._index and self._index[key]["sha256"] == digest
                    else datetime.now(timezone.utc).isoformat()
                ),
                etag=etag,
                last_modified=last_modified,
                source_url=source_url,
            )
            self._index[key] = asdict(record)
            self._write_index()
        return record

    def _read_index(self) -> dict[str, dict[str, Any]]:
        if not self.index_path.exists():
            return {}
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def _write_index(self) -> None:
        raw = json.dumps(self._index, sort_keys=True, indent=2).encode("utf-8") + b"\n"
        self._atomic_write(self.index_path, raw)

    @staticmethod
    def _atomic_write(path: Path, raw: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(descriptor, "wb") as output:
                output.write(raw)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
