"""Build, inspect or restore a private legislative reference mirror."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from packages.data.reference import apply_review, build, digest
from packages.data.reference_store import parse, publish, read_pair, write
from packages.interface.reference_sources import acquire
from packages.interface.session import load_session_config
from packages.interface.session_inputs import ROOT


def read(path):
    return parse(path.read_bytes())


def utc(value):
    instant = datetime.fromisoformat(value)
    if not instant.tzinfo:
        raise ValueError("timestamp requires timezone")
    return instant.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def routes(workspace, config):
    if not workspace or config["siteYear"] != config["sessionYear"]:
        return {}
    from packages.data.generated_lawmakers import lawmaker_key
    site = read(workspace / "config/session.json")
    if any(site[k] != config[k] for k in ("sessionId", "sessionOrdinal", "siteYear", "sessionYear")):
        raise ValueError("route workspace scope mismatch")
    artifacts = workspace / ".artifacts"
    release = read(artifacts / "current.json")["releaseId"]
    report = read(artifacts / "astro-build-report.json")
    if report["status"] != "succeeded" or report["releaseId"] != release:
        return {}
    result = {}
    for p in read(workspace / site["inputFiles"]["lawmakerRoster"]):
        key = lawmaker_key(p["name"])
        if not key or "/" in key or key in (".", ".."):
            continue
        record = artifacts / "releases" / release / "data/lawmakers" / (key + ".json")
        if record.exists() and (workspace / "build-astro/lawmakers" / key / "index.html").exists():
            data = read(record)
            if data["name"] == p["name"] and data["key"] == key and data["isActive"]:
                result[p["sourceId"], p["name"]] = key
    return result


def meeting_slice(sources, roster, bills):
    for hearing in sources.get("hearings", []):
        meeting = hearing.get("committeeMeeting") or {}
        if meeting.get("id") != 97 or not meeting.get("meetingTime", "").startswith("2025-01-10T"):
            continue
        committee = meeting["standingCommittee"]
        cid = committee["id"]
        if committee["sessionId"] != 2:
            continue
        match = next((c for c in roster["committees"] if c["id"] == cid and c["kind"] == "standing"
                      and c["code"] == committee["committeeDetails"]["committeeCode"]["code"]), None)
        if not match:
            continue
        for bill in bills["bills"]:
            if bill["id"] == hearing["billId"] and (bill["type"], bill["number"]) == ("HB", 121):
                staff_ids = {m["staff_id"] for m in roster["staff_memberships"]
                             if m["committee_id"] == cid and m["kind"] == "standing"}
                return {"session_id": 2, "committee": match, "meeting_id": meeting["id"], "time": meeting["meetingTime"], "hearing_id": hearing["id"],
                        "committee_id": cid, "bill": bill, "date_coverage": "observed only",
                        "legislators": roster["legislators"],
                        "staff": [p for p in roster["staff"] if p["id"] in staff_ids],
                        **{label: [m for m in roster[label] if m["committee_id"] == cid and m["kind"] == "standing"]
                           for label in ("memberships", "staff_memberships")}}
    return None


def candidate(args, config):
    sid = config["sessionId"]
    if args.fixtures:
        sources = {p.stem: read(p) for p in args.fixtures.glob("*.json")}
    else:
        sources = acquire(sid, args.cache, refresh=args.refresh, state=args.state)
    override = ROOT / f"inputs/session-overrides/session-{sid}.json"
    names = ROOT / "inputs/normalization/lawmaker-names.json"
    overrides = read(override) if override.exists() else {}
    meta, roster, bills, audit = build(config, sources, overrides=overrides, names=read(names),
                                       profiles=routes(args.routes, config))
    review = args.review or ROOT / f"inputs/session-overrides/reference-{sid}.json"
    if args.review or review.exists():
        apply_review(roster, read(review), audit)
    if not args.fixtures:
        if (len(roster["legislators"]) < 140 or len(roster["committees"]) < 30
                or len(roster["memberships"]) < 400 or (sid == 2 and len(bills["bills"]) < 1700)):
            raise ValueError("suspected truncated Montana sources")
    times = {k: utc(v) for k, v in sources["observations"].items()}
    if not {"legislators", "standing", "bills"} <= times.keys():
        raise ValueError("missing core observation times")
    roster_time = min((v for k, v in times.items() if k != "bills" and not k.endswith("/hearings")),
                      key=datetime.fromisoformat)
    checked = utc(args.as_of or datetime.now(timezone.utc).isoformat())
    manifest = dict(schema_version=1, session_id=sid, session_ordinal=meta["sessionOrdinal"],
                    legislature_id=meta["legislatureId"], legislature_ordinal=meta["legislatureOrdinal"],
                    checked_at=checked, roster=dict(sha256=digest(roster), observed_at=roster_time),
                    bills=dict(sha256=digest(bills), observed_at=times["bills"]))
    audit["corrections"] = {"source": str(override.relative_to(ROOT)), "date_observed": checked[:10],
                            "reason": "Tracker editorial overrides", "name_rules_sha256": digest(read(names)),
                            "fields": {group: {key: {k: v for k, v in changes.items()
                                                    if k in ("position", "name", "displayName")}
                                               for key, changes in edits.items()} for group, edits in overrides.items()}}
    if sid == 2:
        audit["meeting_97"] = meeting_slice(sources, roster, bills)
        if not audit["meeting_97"]:
            audit["errors"].append("No verified meeting 97 / HB 121 match")
    return manifest, roster, bills, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=ROOT / ".pipeline-cache/reference-http")
    parser.add_argument("--state", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--routes", type=Path)
    parser.add_argument("--as-of", help="UTC check timestamp, for reproducible tests")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true")
    mode.add_argument("--cached-only", action="store_true")
    mode.add_argument("--fixtures", type=Path)
    mode.add_argument("--restore", action="store_true")
    mode.add_argument("--status", action="store_true")
    args = parser.parse_args()
    sid = load_session_config(args.config).session_id
    root = args.output.resolve()
    if any(root.is_relative_to(ROOT / p) for p in ("public", "build", "build-astro", ".deploy-stage", "src")):
        parser.error("choose a private output directory")
    status = root / "audit" / str(sid) / "status.json"
    try:
        if args.status:
            path = root / "reference/v1/sessions" / str(sid)
            manifest = read(path / "latest.json")
            read_pair(path, manifest, sid)
        else:
            manifest = publish(root, sid, None if args.restore else candidate(args, read(args.config)))
            write(status, {"error": None})
        ages = {k: int((datetime.now(timezone.utc) - datetime.fromisoformat(manifest[k]["observed_at"])).total_seconds())
                for k in ("roster", "bills")}
        report = root / "audit" / str(sid) / digest(manifest) / "report.json"
        print(json.dumps(dict(last_success=manifest["checked_at"], report=str(report), age_seconds=ages,
                              stale={k: age > (86400 if k == "roster" else 2400) for k, age in ages.items()},
                              coverage=read(report)["coverage"], **read(status))))
    except Exception as error:
        if not args.status:
            write(status, {"error": str(error)})
        raise


if __name__ == "__main__":
    main()
