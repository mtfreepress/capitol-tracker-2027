"""Read-only reference acquisition. Offline readers never instantiate a network client."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from packages.interface.acquire import atomic_write_json, validate_bills_response
from packages.interface.bulk import paged_search
from packages.interface.cache import HttpArtifactCache
from packages.interface.montana import MontanaLegislatureClient
from packages.interface.votes import load_bill_list
from packages.interface.session_inputs import rows, session_metadata

API = "https://api.legmt.gov"
COM = API + "/committees/v1/"


def cached(root, key):
    record = json.loads((root / "index.json").read_bytes())[key]
    raw = (root / record["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError(f"corrupt cache entry {key}")
    return json.loads(raw), record["fetched_at"]


def acquire(sid, root: Path, *, refresh=False, state=None):
    """Use validated site inputs when available. Fetch only supplemental data in that case."""
    if refresh:
        client = MontanaLegislatureClient(root)
        cache = client.cache
    checks = root / f"observed-{sid}.json"
    verified = json.loads(checks.read_bytes()) if checks.exists() else {}

    def observed(key):
        value, fetched = cached(root, key)
        entry = verified.get(key, {})
        if refresh:
            entry = {"fetched": fetched, "checked": datetime.now(timezone.utc).isoformat()}
            verified[key] = entry
        if entry and entry["fetched"] != fetched:
            raise ValueError(f"cache changed outside completed acquisition: {key}")
        return value, entry.get("checked", fetched)

    sources, times, errors = {}, {}, []
    prefix = f"sessions/{sid}"
    session = state / prefix if state else None

    def request(key, endpoint):
        key = f"{sid}/{key}"
        if refresh:
            stale = cache.metrics["staleFallbacks"]
            cache.fetch_json(key, COM + endpoint, attempts=2, timeout=20)
            if cache.metrics["staleFallbacks"] != stale:
                raise ValueError("stale fallback")
        result, times[key] = observed(key)
        return rows(result, key)

    for label in ("legislators", "standing", "nonstanding", "bills"):
        if state:
            http = state / "http"
            key = prefix + "/bills"
            if label != "bills":
                http /= hashlib.sha256(API.encode()).hexdigest()[:16]
                key = f"{prefix}/session-inputs/{label}"
            value, times[label] = cached(http, key)
            if label == "bills":
                listed = load_bill_list(state, sid)
                expected = {(b["id"], b["billType"], b["billNumber"]) for b in listed}
                actual = {(b["id"], b["billType"]["code"], b["billNumber"])
                          for b in rows(value, label) if b.get("billNumber")}
                if len(expected) != len(listed) or expected != actual:
                    raise ValueError("site bill inventory differs from cache")
                for bill in value["content"]:
                    if bill.get("billNumber"):
                        code = bill["billType"]["code"]
                        if not code.isalnum() or type(bill["billNumber"]) is not int:
                            raise ValueError("invalid bill identifier")
                        record = session / "bills/records" / f"{code}-{bill['billNumber']}.json"
                        if json.loads(record.read_bytes()) != bill:
                            raise ValueError(f"site bill {bill['id']} differs from cache")
            elif value != json.loads((session / "session-inputs" / f"{label}.json").read_bytes()):
                raise ValueError(f"site {label} differs from cache")
        else:
            key = f"{sid}/{label}"
            if label == "bills":
                key = prefix + "/bills"
                if refresh:
                    client.fetch_bills(sid)
                    if client.cache.metrics["staleFallbacks"]:
                        raise ValueError("stale bills")
            elif refresh:
                if label == "legislators":
                    cache.fetch_json(key, API + "/legislators/v1/legislators/search?limit=2000",
                                     method="POST", payload={"sessionIds": [sid]})
                elif label == "standing":
                    cache.fetch_json(key, COM + f"standingCommittees/findBySessionId?sessionId={sid}")
                else:
                    lid = session_metadata(rows(sources["legislators"], "legislators"), sid)["legislatureId"]
                    cache.fetch_json(key, COM + f"nonStandingCommittees/findByLegislatureId?legislatureId={lid}")
                if cache.metrics["staleFallbacks"]:
                    raise ValueError("stale roster")
            value, times[label] = observed(key)
        if label == "bills":
            validate_bills_response(value)
        if label in ("legislators", "bills") and (not isinstance(value, dict)
                or value.get("totalElements") != len(value.get("content", []))
                or value.get("last") is not True or value.get("number") != 0):
            raise ValueError(f"missing page metadata for {label}")
        sources[label] = value

    standing = rows(sources["standing"], "standing")
    other = rows(sources["nonstanding"], "nonstanding")
    missing = {c["id"]: c for c in standing if c.get("memberships") is None}
    if missing:
        recovered = {cid: {} for cid in missing}
        for person in rows(sources["legislators"], "legislators"):
            pid = person["id"]
            for item in request(f"person/{pid}", "memberships/findByLegislatorIdAndSessionIdOrLegislatureId"
                                f"?legislatorId={pid}&sessionId={sid}"):
                parent = item["standingCommittee"]
                if parent["sessionId"] != sid or item["legislatorId"] != pid:
                    raise ValueError("membership scope mismatch")
                if parent["id"] in missing:
                    group = recovered[parent["id"]]
                    if group.setdefault(item["id"], item) != item:
                        raise ValueError("inconsistent membership")
        for cid, committee in missing.items():
            committee["memberships"] = list(recovered[cid].values())

    for kind, committees in [("Standing", standing), ("NonStanding", other)]:
        for c in committees:
            for label in ("memberships", "staffMemberships"):
                if c.get(label) is not None:
                    continue
                field = kind[0].lower() + kind[1:] + "CommitteeId"
                key = f"{label}/{kind}/{c['id']}"
                try:
                    c[label] = request(key, f"{label}/findBy{kind}CommitteeId?{field}={c['id']}")
                except (KeyError, OSError, RuntimeError, ValueError):
                    errors.append(key)

    ids = sorted({m["staffId"] for c in standing + other if isinstance(c.get("staffMemberships"), list) for m in c["staffMemberships"]
                  if isinstance(m, dict) and type(m.get("staffId")) is int and m["staffId"] > 0})
    sources["staff"] = []
    if ids:
        class StaffPages:
            def fetch_json(self, key, url, **options):
                if refresh:
                    stale = cache.metrics["staleFallbacks"]
                    cache.fetch_json(key, url, **options)
                    if cache.metrics["staleFallbacks"] != stale:
                        raise ValueError("stale staff")
                page, times[key] = observed(key)
                return page, False

        try:
            staff = paged_search(StaffPages(), f"{sid}/staff", API + "/legislators/v1/staffMembers/search",
                                 {"staffMemberIds": ids}, limit=50)
            if any(p["id"] not in ids for p in staff):
                raise ValueError("staff filter ignored")
            sources["staff"] = staff
        except (KeyError, OSError, RuntimeError, ValueError) as exc:
            errors.append(f"staff: {exc}")
    if sid == 2:
        try:
            sources["hearings"] = request("hearings", "standingCommitteeMeetingBillHearings/findBySessionId?sessionId=2")
        except (KeyError, OSError, RuntimeError, ValueError):
            errors.append("hearings")
    if refresh:
        atomic_write_json(checks, verified)
    sources["observations"] = times
    sources["errors"] = errors
    sources["requests"] = cache.metrics["requests"] if refresh else 0
    return sources
