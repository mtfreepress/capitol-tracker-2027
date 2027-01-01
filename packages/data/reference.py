"""Session-scoped reference projections. No filesystem or network access."""
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json

from packages.interface.session_inputs import (
    POSITIONS, ROLES, SINGULAR_POSITIONS, index_by_id, rows, session_metadata, validate_overrides,
)

OBSERVED = {"start": None, "end": None, "basis": "observed"}
CHAMBER = {"HOUSE": "H", "SENATE": "S"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def valid_id(value):
    return type(value) is int and 0 < value < 2**53


def unique(records, label):
    indexed = index_by_id(records, label)
    if not all(map(valid_id, indexed)):
        raise ValueError(f"unsafe {label} id")
    return dict(sorted(indexed.items()))


def complete(value, label):
    result = rows(value, label)
    if isinstance(value, dict) and (value.get("first") is False or value.get("number", 0) != 0
                                   or value.get("numberOfElements", len(result)) != len(result)):
        raise ValueError(f"incomplete {label}")
    return result


def span(record):
    # Neither the meaning nor inclusivity of these civil dates is documented.
    return [record.get("startDate"), record.get("endDate")]


def full_name(person, fields):
    return " ".join(str(person[f]).strip() for f in fields if person.get(f))


def build(config, sources, *, overrides=None, names=None, profiles=None):
    sid = config["sessionId"]
    people = unique(complete(sources["legislators"], "legislators"), "legislators")
    meta = session_metadata(people.values(), sid)
    if any(config.get(k, meta[k]) != meta[k] for k in
           ("sessionOrdinal", "sessionYear", "legislatureId", "legislatureOrdinal")):
        raise ValueError("session metadata mismatch")
    lid = meta["legislatureId"]
    standing = unique(complete(sources["standing"], "standing"), "standing")
    other = unique(complete(sources.get("nonstanding", []), "nonstanding"), "nonstanding")
    raw_bills = unique(complete(sources["bills"], "bills"), "bills")
    if not valid_id(sid) or not valid_id(lid) or not standing or not raw_bills:
        raise ValueError("empty core source")
    overrides = overrides or {}
    validate_overrides(overrides, people, standing)
    names = names or {}
    coverage = dict(standing="complete", nonstanding="complete" if "nonstanding" in sources else "unavailable",
                    leadership="unavailable" if config.get("sineDieDate") else "complete", staff="complete")
    issues = defaultdict(list)
    dates = {}
    audit = {"issues": issues, "source_dates": dates, "coverage": coverage,
             "observations": sources["observations"], "requests": sources.get("requests", 0),
             "errors": sources.get("errors", []), "sources": {}}
    for label in ("legislators", "standing", "nonstanding", "staff", "bills", "hearings"):
        if label in sources:
            records = complete(sources[label], label)
            audit["sources"][label] = {"rows": len(records), "sha256": digest(sources[label])}
    base = {"schema_version": 1, "session_id": sid}
    roster = dict(base, legislature_id=lid, legislators=[], committees=[], memberships=[],
                  staff=[], staff_memberships=[], coverage=coverage)
    bills = dict(base, bills=[])
    offices, seats = defaultdict(list), defaultdict(list)
    for pid, p in people.items():
        edits = overrides.get("lawmakers", {}).get(str(pid), {})
        short = full_name(p, ("firstName", "lastName"))
        long = full_name(p, ("namePrefix", "firstName", "middleName", "lastName", "nameSuffix"))
        official = p.get("displayName") or short
        name = edits.get("name", names.get(official, official))
        aliases = sorted({short, long, official, names.get(official, official)} - {name, ""})
        chamber = CHAMBER.get(p.get("chamber"))
        district = (p.get("district") or {}).get("number")
        if not name or not chamber or not valid_id(district) or p["district"].get("chamber", p["chamber"]) != p["chamber"]:
            raise ValueError(f"invalid legislator {pid}")
        position = edits.get("position", p.get("position"))
        if position and position not in POSITIONS:
            issues["unexpected_position"].append([pid, position])
            position = None
            coverage["leadership"] = "partial"
        if position in SINGULAR_POSITIONS:
            offices[chamber, position].append(pid)
        seats[chamber, district].append(pid)
        dates[f"person/{pid}"] = span(p)
        term = dict(OBSERVED, chamber=chamber, district=district,
                    position=None if config.get("sineDieDate") else position)
        key = (profiles or {}).get((pid, name)) if config["sessionYear"] == config["siteYear"] else None
        roster["legislators"].append(dict(id=pid, name=name, aliases=aliases, profile_key=key, terms=[term]))
    conflicts = set()
    for (chamber, role), ids in offices.items():
        if len(ids) > 1:
            issues["duplicate_leadership"].append([chamber, role, ids])
            conflicts.update(ids)
            if coverage["leadership"] == "complete":
                coverage["leadership"] = "partial"
    ambiguous = set()
    for seat, ids in seats.items():
        if len(ids) > 1:
            issues["competing_seats"].append([*seat, ids])
            ambiguous.update(ids)
    keys = Counter(p["profile_key"] for p in roster["legislators"])
    for p in roster["legislators"]:
        if p["id"] in conflicts:
            p["terms"][0]["position"] = None
        if p["id"] in ambiguous or keys[p["profile_key"]] > 1:
            p["profile_key"] = None

    staff = {}
    for p in complete(sources.get("staff", []), "staff"):
        pid = p.get("id")
        name = p.get("displayName") or full_name(p, ("firstName", "lastName"))
        if not valid_id(pid) or not name or not isinstance(name, str) or not isinstance(p.get("title"), (str, type(None))):
            issues["invalid_staff"].append(pid)
            coverage["staff"] = "partial"
            continue
        if pid in staff:
            raise ValueError("duplicate staff")
        staff[pid] = dict(OBSERVED, id=pid, name=name, title=p.get("title"))
        dates[f"staff/{pid}"] = span(p)
    used = set()
    for kind, committees in [("standing", standing), ("nonstanding", other)]:
        for cid, c in committees.items():
            if (c.get("sessionId") != sid if kind == "standing" else c.get("legislatureId") != lid):
                raise ValueError(f"wrong {kind} scope {cid}")
            code = (c.get("committeeDetails") or {}).get("committeeCode") or {}
            if "committee of the whole" in (code.get("name") or "").lower() or code.get("code") in ("CWH", "CWS"):
                issues["whole_excluded"].append(cid)
                continue
            name = code.get("name")
            if kind == "standing":
                name = overrides.get("committees", {}).get(str(cid), {}).get("displayName", name)
            if not name or not code.get("code"):
                issues["committee_code"].append([kind, cid])
                coverage[kind] = "partial"
                if not name:
                    continue
            roster["committees"].append(dict(kind=kind, id=cid, code=code.get("code"), name=name,
                                             chamber=CHAMBER.get(c.get("chamber"))))
            for is_staff in (False, True):
                label = "staff_memberships" if is_staff else "memberships"
                group = "staff" if is_staff else kind
                members = c.get("staffMemberships" if is_staff else "memberships")
                if not isinstance(members, list):
                    if group == "standing":
                        raise ValueError(f"missing memberships for {cid}")
                    issues["missing_array"].append([group, cid])
                    coverage[group] = "partial"
                    continue
                if not members:
                    issues["empty_array"].append([label, kind, cid])
                for m in members:
                    m = m if isinstance(m, dict) else {}
                    parent = m.get("standingCommittee" if kind == "standing" else "nonStandingCommittee")
                    scope, expected = ("sessionId", sid) if kind == "standing" else ("legislatureId", lid)
                    if parent is not None and (parent.get("id") != cid or parent.get(scope, expected) != expected):
                        raise ValueError(f"wrong membership scope {cid}")
                    mid = m.get("id")
                    pid = m.get("staffId" if is_staff else "legislatorId")
                    if not valid_id(mid) or not valid_id(pid) or pid not in (staff if is_staff else people):
                        issues["unresolved"].append([label, kind, cid, mid, pid])
                        coverage[group] = "partial"
                        continue
                    role_type = m.get("staffMembershipType" if is_staff else "type")
                    role = role_type.get("code") if isinstance(role_type, dict) else None
                    if not isinstance(role, str) or (not is_staff and role not in ROLES):
                        issues["unexpected_role"].append([label, mid, role])
                        coverage[group] = "partial"
                        role = None
                    row = dict(OBSERVED, id=mid, kind=kind, committee_id=cid, role_code=role)
                    row["staff_id" if is_staff else "legislator_id"] = pid
                    if is_staff:
                        used.add(pid)
                    roster[label].append(row)
                    dates[f"{label}/{kind}/{mid}"] = span(m)
    roster["staff"] = [staff[i] for i in sorted(used)]
    if not used:
        coverage["staff"] = "unavailable"
    for label in ("memberships", "staff_memberships"):
        roster[label].sort(key=lambda m: (m["kind"], m["id"]))
    audit["staff_roles"] = dict(Counter(m["role_code"] or "unknown" for m in roster["staff_memberships"]))
    for role in ("CL", "AT"):
        if role not in audit["staff_roles"]:
            issues["absent_staff_category"].append(role)
    committee_codes = {c["id"]: c["code"] for c in roster["committees"] if c["kind"] == "standing"}
    for hearing in sources.get("hearings", []):
        committee = (hearing.get("committeeMeeting") or {}).get("standingCommittee") or {}
        code = ((committee.get("committeeDetails") or {}).get("committeeCode") or {}).get("code")
        if committee.get("sessionId") != sid or not code or committee_codes.get(committee.get("id")) != code:
            issues["unmatched_hearing"].append([hearing.get("id"), committee.get("id"), code])
    for bid, b in raw_bills.items():
        if b.get("sessionId") != sid:
            raise ValueError(f"wrong bill scope {bid}")
        code = (b.get("billType") or {}).get("code")
        if not code and b.get("billNumber") is None:
            continue  # Unnumbered drafting requests lack a bill type.
        if not code:
            raise ValueError(f"missing bill type {bid}")
        row = dict(id=bid, type=code, number=b.get("billNumber"), cosponsor_ids=None)
        for key, field in [("sponsor_id", "sponsorId"), ("carrier_id", "carrierId")]:
            pid = b.get(field)
            if pid is not None and (not valid_id(pid) or pid not in people):
                issues["unresolved"].append([field, bid, pid])
                pid = None
            row[key] = pid
        bills["bills"].append(row)
    if not bills["bills"] and any(b.get("sponsorId") for b in raw_bills.values()):
        raise ValueError("no usable bills")
    audit["counts"] = {k: len(v) for k, v in {**roster, **bills}.items() if isinstance(v, list)}
    return meta, roster, bills, audit


def apply_review(roster, review, audit):
    """Only explicit, sourced civil intervals can replace undated observations."""
    if not review:
        return
    if review["session_id"] != roster["session_id"]:
        raise ValueError("wrong review session")
    people = {p["id"]: p for p in roster["legislators"]}
    corrected = set()
    evidence = []
    for change in review["records"]:
        label = change["entity"]
        proof = {k: change[k] for k in ("source", "reason", "date", "entity")}
        if not all(isinstance(v, str) and v.strip() for v in proof.values()):
            raise ValueError("missing correction provenance")
        date.fromisoformat(proof["date"])
        start, end = change["start"], change["end"]
        if not (start or end) or (start and end and start >= end):
            raise ValueError("invalid reviewed interval")
        for bound in (start, end):
            if bound and date.fromisoformat(bound).isoformat() != bound:
                raise ValueError("invalid civil date")
        interval = dict(start=start, end=end, basis="effective")
        if label in ("term", "vacancy"):
            chamber, district = change["chamber"], change["district"]
            if chamber not in ("H", "S") or not valid_id(district):
                raise ValueError("invalid seat")
            proof.update(chamber=chamber, district=district)
            if label == "term":
                pid = change["id"]
                proof["id"] = pid
                person = people[pid]
                if pid not in corrected:
                    person.update(terms=[], profile_key=None)
                    corrected.add(pid)
                person["terms"].append(dict(interval, chamber=chamber, district=district, position=None))
        elif label in ("memberships", "staff_memberships"):
            proof.update(kind=change["kind"], id=change["id"])
            matches = [m for m in roster[label] if m["kind"] == proof["kind"] and m["id"] == proof["id"]]
            if len(matches) != 1 or matches[0]["basis"] != "observed":
                raise ValueError("ambiguous reviewed assignment")
            matches[0].update(interval)
        else:
            raise ValueError("unknown correction entity")
        evidence.append({**proof, **interval})
    for pid in corrected:
        people[pid]["terms"].sort(key=lambda t: (t["start"] or "", t["end"] or "", t["district"]))
    audit["review"] = evidence
