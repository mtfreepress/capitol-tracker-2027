"""Private file mirror. One advisory lock per session, immutable pairs, atomic pointer."""
import fcntl
import hashlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

from jsonschema import Draft7Validator, FormatChecker

from packages.data.reference import digest, encode, unique

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "config/reference-v1.schema.json").read_bytes())
KINDS = ("roster", "bills")


def parse(raw):
    def distinct(pairs):
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError("duplicate JSON key")
        return value
    return json.loads(raw, object_pairs_hook=distinct)


def check(label, value):
    schema = {"definitions": SCHEMA["definitions"], "$ref": "#/definitions/" + label}
    validator = Draft7Validator(schema, format_checker=FormatChecker())
    error = next(validator.iter_errors(value), None)
    if error:
        raise ValueError(f"{label} {error.json_path}: {error.message}")


def validate(manifest, roster, bills, sid):
    check("manifest", manifest)
    expected = {2: (20251, 69), 3: (20271, 70)}
    if sid in expected and (manifest["session_ordinal"], manifest["legislature_ordinal"]) != expected[sid]:
        raise ValueError("wrong session ordinals")
    if sid == 3 and manifest["legislature_id"] != 3:
        raise ValueError("wrong legislature")
    for kind, obj in zip(KINDS, (roster, bills)):
        check(kind, obj)
        if obj["session_id"] != sid or manifest["session_id"] != sid:
            raise ValueError("session mismatch")
        if digest(obj) != manifest[kind]["sha256"]:
            raise ValueError("digest mismatch")
        if datetime.fromisoformat(manifest[kind]["observed_at"]) > datetime.fromisoformat(manifest["checked_at"]):
            raise ValueError("observation after check")
    if roster["legislature_id"] != manifest["legislature_id"]:
        raise ValueError("legislature mismatch")
    people = unique(roster["legislators"], "legislators")
    staff = unique(roster["staff"], "staff")
    unique(bills["bills"], "bills")
    committees = set()
    for label in ("committees", "memberships", "staff_memberships"):
        keys = {(r["kind"], r["id"]) for r in roster[label]}
        if len(keys) != len(roster[label]):
            raise ValueError(f"duplicate {label}")
        if label == "committees":
            committees = keys
            continue
        field, directory = ("staff_id", staff) if label == "staff_memberships" else ("legislator_id", people)
        for m in roster[label]:
            if (m["kind"], m["committee_id"]) not in committees or m[field] not in directory:
                raise ValueError(f"dangling {label}")
    terms = [t for person in people.values() for t in person["terms"]]
    for item in terms + list(staff.values()) + roster["memberships"] + roster["staff_memberships"]:
        start, end = item["start"], item["end"]
        for bound in (start, end):
            if bound is not None and date.fromisoformat(bound).isoformat() != bound:
                raise ValueError("invalid date")
        if item["basis"] == "effective" and (not (start or end) or (start and end and start >= end)):
            raise ValueError("invalid interval")
    for b in bills["bills"]:
        for pid in [b["sponsor_id"], b["carrier_id"], *(b["cosponsor_ids"] or [])]:
            if pid is not None and pid not in people:
                raise ValueError("dangling bill reference")


def read_pair(path, manifest, sid):
    check("manifest", manifest)
    objects = []
    for kind in KINDS:
        sha = manifest[kind]["sha256"]
        raw = (path / kind / (sha + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"corrupt {kind}")
        objects.append(parse(raw))
    validate(manifest, *objects, sid)
    return objects


def write(path, value, *, immutable=False):
    raw = encode(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"immutable file mismatch {path}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def changes(old, new):
    def index(records):
        return {f"{r.get('kind', '')}/{r['id']}": r for r in records}
    result = {}
    for label in ("legislators", "committees", "memberships", "staff", "staff_memberships", "bills"):
        before, after = index(old.get(label, [])), index(new[label])
        lost = sorted(before.keys() - after.keys())
        if label in ("legislators", "committees", "memberships", "bills") and len(lost) > max(1, len(before) * .1):
            raise ValueError(f"mass loss of {label}: {len(lost)}")
        result[label] = {"lost": lost, "added": sorted(after.keys() - before.keys()),
                         "changed": {k: [before[k], after[k]] for k in sorted(before.keys() & after.keys())
                                     if before[k] != after[k]}}
    return result


def publish(root, sid, candidate=None):
    """None explicitly restores the previous verified pair. History is outside the mirror."""
    path = root / "reference/v1/sessions" / str(sid)
    private = root / "audit" / str(sid)
    private.mkdir(parents=True, exist_ok=True)
    latest = path / "latest.json"
    previous = private / "previous.json"
    watermark = private / "restored-from.json"
    with (private / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = parse(latest.read_bytes()) if latest.exists() else None
        if candidate is None:
            target = parse(previous.read_bytes())
            read_pair(path, target, sid)
            if current and current != target:
                write(watermark, current)
            write(latest, target)
            return target
        manifest, roster, bills, audit = candidate
        validate(manifest, roster, bills, sid)
        old = {}
        if current:
            for pointer in [current, parse(watermark.read_bytes()) if watermark.exists() else current]:
                if any(pointer[k] != manifest[k] for k in ("session_ordinal", "legislature_id", "legislature_ordinal")):
                    raise ValueError("session identity changed")
                if (datetime.fromisoformat(pointer["checked_at"]) > datetime.fromisoformat(manifest["checked_at"])
                        or any(datetime.fromisoformat(pointer[k]["observed_at"]) >
                               datetime.fromisoformat(manifest[k]["observed_at"]) for k in KINDS)):
                    raise ValueError("out of order")
            prior_roster, prior_bills = read_pair(path, current, sid)
            old = {**prior_roster, **prior_bills}
            if current == manifest:
                return current
            if current["checked_at"] == manifest["checked_at"]:
                raise ValueError("conflicting generation")
            prior = parse((private / digest(current) / "report.json").read_bytes())
            audit["interval_changes"] = {k: [v, audit["source_dates"][k]] for k, v in prior["source_dates"].items()
                                         if k in audit["source_dates"] and v != audit["source_dates"][k]}
        audit["diff"] = changes(old, {**roster, **bills})
        for key, (before, after) in audit["diff"]["bills"]["changed"].items():
            for field in ("sponsor_id", "carrier_id"):
                if before[field] is not None and before[field] != after[field]:
                    audit.setdefault("issues", {}).setdefault("changed_bill_reference", []).append(
                        [after["id"], field, before[field], after[field]])
        for kind, value in zip(KINDS, (roster, bills)):
            write(path / kind / (manifest[kind]["sha256"] + ".json"), value, immutable=True)
        read_pair(path, manifest, sid)
        history = private / digest(manifest)
        write(history / "report.json", audit)
        if audit.get("meeting_97"):
            write(history / "meeting-97.json", dict(audit["meeting_97"], manifest=manifest))
        write(history / "manifest.json", manifest, immutable=True)
        if current:
            write(previous, current)
        write(latest, manifest)
        return manifest
