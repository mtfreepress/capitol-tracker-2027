"""Acquire or import official session rosters and committees into reviewable inputs."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import html
import json
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from packages.interface.acquire import atomic_write_json
from packages.interface.cache import HttpArtifactCache
from packages.interface.people import legislator_lookup

ROOT = Path(__file__).resolve().parents[2]
SOURCE_NAMES = ("legislators", "standing", "nonstanding", "types", "directory")
CHAMBERS = {"HOUSE": "house", "SENATE": "senate", "JOINT": "joint"}
ROLES = {"CH": "chair", "VC": "vice-chair", "ME": "member"}
POSITIONS = {
    "SPEAKER": "Speaker of the House", "PRESIDENT": "President of the Senate",
    "SPEAKER_PRO_TEMPOR": "Speaker Pro Tempore", "PRESIDENT_PRO_TEMPOR": "President Pro Tempore",
    "MAJORITY_LEADER": "Majority Leader", "MINORITY_LEADER": "Minority Leader",
    "MAJORITY_WHIP": "Majority Whip", "MINORITY_WHIP": "Minority Whip",
}
SINGULAR_POSITIONS = set(POSITIONS) - {"MAJORITY_WHIP", "MINORITY_WHIP"}
LAWMAKER_OVERRIDES = {"name", "locale", "phone", "email", "image_path", "note", "position"}
COMMITTEE_OVERRIDES = {"committeeKey", "displayName", "usualDays", "usualTime", "type", "room"}


def rows(value, label):
    if isinstance(value, list):
        result = value
    elif isinstance(value, dict) and isinstance(value.get("content"), list):
        result = value["content"]
        for key in ("totalElements", "recordCount"):
            if key in value and value[key] != len(result):
                raise ValueError(f"{label}: incomplete response ({key}={value[key]}, received {len(result)})")
        if value.get("last") is False or value.get("totalPages", 1) > 1:
            raise ValueError(f"{label}: response has more pages")
    else:
        raise ValueError(f"{label}: expected array or complete content response")
    if any(not isinstance(item, dict) for item in result):
        raise ValueError(f"{label}: records must be objects")
    return result


def index_by_id(records, label):
    indexed = {}
    for record in records:
        identity = record.get("id")
        if type(identity) is not int or identity < 1 or identity in indexed:
            raise ValueError(f"{label}: missing, invalid or duplicate id {identity!r}")
        indexed[identity] = record
    return indexed


def session_metadata(legislators, session_id):
    definitions = []
    for person in legislators:
        memberships = [m.get("session") for m in person.get("sessionMemberships", [])
                       if isinstance(m, dict) and isinstance(m.get("session"), dict)
                       and m["session"].get("id") == session_id]
        if len(memberships) != 1:
            raise ValueError(f"legislator {person.get('id')}: expected one membership for session {session_id}")
        session = memberships[0]
        legislature = session.get("legislature") or {}
        try:
            ordinal, legislature_ordinal = int(session["ordinals"]), int(legislature["ordinals"])
            year = int(session["startDate"][:4])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"session {session_id}: missing session/legislature metadata") from None
        if ordinal // 10 != year or type(legislature.get("id")) is not int:
            raise ValueError(f"session {session_id}: inconsistent session year/ordinal or legislature ID")
        definitions.append({"sessionId": session_id, "sessionYear": year, "sessionOrdinal": ordinal,
                            "legislatureId": legislature["id"], "legislatureOrdinal": legislature_ordinal,
                            "startDate": session["startDate"], "sineDieDate": session.get("sineDieDate")})
    if not definitions or any(d != definitions[0] for d in definitions):
        raise ValueError("empty roster or inconsistent target-session definitions")
    return definitions[0]


def validate_overrides(overrides, people, committees):
    if not isinstance(overrides, dict) or set(overrides) - {"lawmakers", "committees"}:
        raise ValueError("overrides must contain only lawmakers and committees objects")
    for group, allowed, identities in [("lawmakers", LAWMAKER_OVERRIDES, people),
                                        ("committees", COMMITTEE_OVERRIDES, committees)]:
        values = overrides.get(group, {})
        if not isinstance(values, dict):
            raise ValueError(f"overrides.{group} must be an object keyed by source ID")
        for identity, edits in values.items():
            if identity not in {str(i) for i in identities}:
                raise ValueError(f"overrides.{group}: unknown source ID {identity}")
            if not isinstance(edits, dict) or set(edits) - allowed:
                raise ValueError(f"overrides.{group}.{identity}: unsupported fields")
            for key, value in edits.items():
                if value is not None and not isinstance(value, str):
                    raise ValueError(f"overrides.{group}.{identity}.{key}: expected string or null")
                if key in {"name", "committeeKey", "displayName"} and not value:
                    raise ValueError(f"overrides.{group}.{identity}.{key}: cannot be empty")
            if "position" in edits and edits["position"] is not None and edits["position"] not in POSITIONS:
                raise ValueError(f"overrides.{group}.{identity}: unknown position")


def display_committee_name(name, chamber):
    name = html.unescape(name).strip()
    name = re.sub(r"^\([HS]\)\s*", "", name)
    return name if name.startswith(("House ", "Senate ", "Joint ")) else chamber.title() + " " + name


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def profile_fields(photos, year, person):
    identity = person["id"]
    entry = photos.get(str(identity))
    if not entry or any(entry[key] != person[key] for key in ("firstName", "lastName")):
        return None, None, None
    filename = entry["file"]
    path = f"portraits/{year}/{filename}"
    if not re.fullmatch(rf"{identity}-[a-f0-9]{{12}}\.(jpg|png)", filename) or not (ROOT / "public/images" / path).is_file():
        raise ValueError(f"Invalid or missing portrait for legislator {identity}")
    return path, entry.get("city"), entry.get("phone")


def read_contacts(path):
    contacts = {}
    if not path.exists():
        return contacts
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if rows.fieldnames != ["sourceId", "name", "district", "missing", "city", "phone"]:
            raise ValueError(f"{path}: expected sourceId,name,district,missing,city,phone")
        seen = set()
        for row in rows:
            location = f"{path}:{rows.line_num}"
            if None in row or None in row.values():
                raise ValueError(f"{location}: expected six columns")
            identity = row["sourceId"].strip()
            if not identity.isdecimal() or int(identity) in seen:
                raise ValueError(f"{location}: invalid or duplicate sourceId {identity!r}")
            seen.add(int(identity))
            city, phone = row["city"].strip(), row["phone"].strip()
            if not city and not phone:
                continue
            if phone:
                digits = re.sub(r"[ ().-]", "", phone)
                if not re.fullmatch(r"[0-9]{10}", digits):
                    raise ValueError(f"{location}: expected a 10-digit phone number")
                phone = f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
            contacts[int(identity)] = {"district": row["district"].strip(), "city": city, "phone": phone}
    return contacts


def archived_service(year):
    """Use the newest matching cumulative roster, including members returning after a gap."""
    path = ROOT / "inputs/sessions" / str(year) / "service-history.json"
    if not path.is_file():
        return {}, {}
    settings = json.loads(path.read_text())
    history = {}
    for previous in sorted(settings["rosterYears"]):
        if previous >= year:
            raise ValueError(f"Expected a roster before {year}, got {previous}")
        roster = ROOT / "inputs/lawmakers" / f"legislator-roster-{previous}.json"
        seen = set()
        for member in json.loads(roster.read_text()):
            name = member["name"]
            if name in seen:
                raise ValueError(f"{roster}: ambiguous historical name {name}")
            seen.add(name)
            history[name] = {(int(s["year"]), s["chamber"]) for s in member["sessions"]}
    return history, settings["additionalService"]


def service_history(record, year, chamber, history, additions):
    name = record["name"]
    prior = history.get(name, set()).copy()
    extra = additions.get(str(record["sourceId"]))
    if extra:
        if extra["name"] != name:
            raise ValueError(f"Historical service ID does not match {name}")
        for body in ("house", "senate"):
            prior.update((term, body) for term in extra.get(body, []))
    if any(term >= year or body not in {"house", "senate"} for term, body in prior):
        raise ValueError(f"Invalid prior service for {name}")
    return [{"year": str(term), "chamber": body} for term, body in sorted(prior)] + [
        {"year": str(year), "chamber": chamber}
    ]


def build_inputs(sources, session_id, overrides=None, *, contacts=None):
    """Validate source data and resolve session portraits before writing output."""
    people = rows(sources["legislators"], "legislators")
    people_by_id = index_by_id(people, "legislators")
    contacts = contacts or {}
    unknown = contacts.keys() - people_by_id.keys()
    if unknown:
        raise ValueError(f"Manual contacts have unknown legislator IDs: {sorted(unknown)}")
    metadata = session_metadata(people, session_id)
    year = metadata["sessionYear"]
    manifest = ROOT / "inputs/sessions" / str(year) / "portraits.json"
    photos = {}
    if manifest.is_file():
        catalog = json.loads(manifest.read_text())
        if catalog["sessionId"] == session_id:
            photos = catalog["people"]
    standing = rows(sources["standing"], "standing committees")
    committees_by_id = index_by_id(standing, "standing committees")
    for committee in standing:
        if committee.get("sessionId") != session_id:
            raise ValueError(f"committee {committee['id']}: wrong or missing sessionId")
    overrides = overrides or {}
    validate_overrides(overrides, people_by_id, committees_by_id)
    directory = rows(sources.get("directory", []), "committee directory")
    # WordPress IDs are unrelated to API IDs; never join by name or take an old-session entry.
    links = {}
    ignored_directory = 0
    for entry in directory:
        if entry.get("lawsSessionId") != session_id or entry.get("committeeType") != "StandingCommittee":
            ignored_directory += 1
            continue
        identity = entry.get("lawsId")
        if identity in links:
            raise ValueError(f"committee directory: duplicate session/committee pair {identity}")
        links[identity] = entry
    types = rows(sources.get("types", []), "committee types")
    types_by_id = index_by_id(types, "committee types")
    nonstanding = rows(sources.get("nonstanding", []), "nonstanding committees")
    for entry in nonstanding:
        if entry.get("legislatureId") != metadata["legislatureId"]:
            raise ValueError(f"nonstanding committee {entry.get('id')}: wrong or missing legislatureId")

    warnings, committee_rows, committee_directory, assignments = [], [], [], []
    assigned = collections.defaultdict(list)
    missing_schedules, missing_members = [], []
    keys = set()
    for committee in sorted(standing, key=lambda c: c["id"]):
        identity = committee["id"]
        chamber = CHAMBERS.get(committee.get("chamber"))
        details = committee.get("committeeDetails") or {}
        code = details.get("committeeCode") or {}
        if chamber is None or not code.get("name"):
            raise ValueError(f"committee {identity}: missing chamber or name")
        display = display_committee_name(code["name"], chamber)
        days = committee.get("defaultDays") or []
        if any(not isinstance(d, dict) or not d.get("dayOfWeek") for d in days):
            raise ValueError(f"committee {identity}: invalid meeting weekdays")
        row = {"sourceId": identity, "chamber": chamber, "committeeKey": slug(display),
               "displayName": display, "usualDays": ", ".join(d["dayOfWeek"].title() for d in days),
               "usualTime": details.get("defaultTime") or "", "room": details.get("defaultRoom") or "",
               # Fiscal/policy is an editorial classification, not the state's committee type.
               "type": "", "sourceCommitteeType": (code.get("committeeType") or {}).get("description")}
        row.update(overrides.get("committees", {}).get(str(identity), {}))
        key = row["committeeKey"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key) or key in keys:
            raise ValueError(f"committee {identity}: duplicate or unsafe committee key {key!r}")
        keys.add(key)
        if not row["usualDays"] or not row["usualTime"] or str(row["room"] or "").lower() in {"", "tbd"}:
            missing_schedules.append(identity)
        source_type = code.get("committeeType") or {}
        if types_by_id and source_type.get("id") not in types_by_id:
            raise ValueError(f"committee {identity}: unknown committee type ID")
        web = links.get(identity, {})
        committee_directory.append({"committee_id": str(identity), "title": code["name"],
                                    "committeeKey": key, "committee_type": row["sourceCommitteeType"],
                                    "link": web.get("link"), "id": web.get("id"), "sessionId": session_id})
        committee_rows.append(row)
        memberships = committee.get("memberships")
        if not isinstance(memberships, list):
            raise ValueError(f"committee {identity}: missing memberships array")
        if not memberships:
            missing_members.append(identity)
        seen_members = set()
        for membership in memberships:
            person_id = membership.get("legislatorId")
            if person_id not in people_by_id:
                raise ValueError(f"committee {identity}: unknown legislatorId {person_id}")
            if person_id in seen_members:
                raise ValueError(f"committee {identity}: duplicate legislatorId {person_id}")
            seen_members.add(person_id)
            role = ROLES.get((membership.get("type") or {}).get("code"))
            if role is None:
                raise ValueError(f"committee {identity}: unsupported membership role")
            assigned[person_id].append({"committee": key, "role": role})
            assignments.append({"committee": key, "legislatorId": person_id, "role": role})

    position_groups = collections.defaultdict(list)
    for person in people:
        edits = overrides.get("lawmakers", {}).get(str(person["id"]), {})
        position = edits.get("position", person.get("position"))
        if position is not None and position not in POSITIONS:
            raise ValueError(f"legislator {person['id']}: unsupported position {position!r}")
        if position in SINGULAR_POSITIONS:
            position_groups[(person["chamber"], position)].append(person["id"])
    conflicts = [{"chamber": chamber, "position": position, "legislatorIds": identities,
                  "legislatorNames": [f"{people_by_id[i]['firstName']} {people_by_id[i]['lastName']}" for i in identities]}
                 for (chamber, position), identities in sorted(position_groups.items()) if len(identities) > 1]
    conflicted = {i for c in conflicts for i in c["legislatorIds"]}
    roster, official, districts, names = [], [], set(), set()
    history, additions = archived_service(year)
    name_rules = json.loads((ROOT / "inputs/normalization/lawmaker-names.json").read_text())
    for person in sorted(people, key=lambda p: p["id"]):
        identity = person["id"]
        chamber = CHAMBERS.get(person.get("chamber"))
        district = person.get("district") or {}
        number = district.get("number")
        if chamber not in {"house", "senate"} or type(number) is not int or number < 1:
            raise ValueError(f"legislator {identity}: missing chamber or district")
        if district.get("chamber") != person["chamber"]:
            raise ValueError(f"legislator {identity}: conflicting district chamber")
        district_key = ("HD" if chamber == "house" else "SD") + f" {number}"
        if district_key in districts:
            raise ValueError(f"duplicate current district {district_key}; review membership dates")
        districts.add(district_key)
        first, last = person.get("firstName"), person.get("lastName")
        if not first or not last:
            raise ValueError(f"legislator {identity}: missing name")
        edits = overrides.get("lawmakers", {}).get(str(identity), {})
        position = edits.get("position", person.get("position"))
        title = POSITIONS.get(position) if identity not in conflicted else None
        image_path, city, phone = profile_fields(photos, year, person)
        contact = contacts.get(identity, {})
        if contact and contact["district"] != district_key:
            raise ValueError(f"Manual contact for legislator {identity}: expected {district_key}")
        record = {"sourceId": identity, "name": person.get("displayName") or f"{first} {last}",
                  "first_name": first, "last_name": last, "district": district_key,
                  "party": (person.get("politicalParty") or {}).get("code"),
                  "locale": person.get("city") or city or contact.get("city") or None,
                  "phone": person.get("phoneNumber") or phone or contact.get("phone") or None,
                  "email": person.get("emailAddress"), "active": True,
                  "committees": assigned[identity], "note": "", "source": "https://legislators.legmt.gov/",
                  "image_path": image_path, "leadership_title": title, "sourcePosition": person.get("position")}
        record.update({k: v for k, v in edits.items() if k != "position"})
        if "name" not in edits:
            record["name"] = name_rules.get(record["name"], record["name"])
        if record["name"] in names:
            raise ValueError(f"duplicate display name {record['name']!r}; add a name override")
        record["sessions"] = service_history(record, year, chamber, history, additions)
        names.add(record["name"])
        roster.append(record)
        official.append({"First Name": first, "Last Name": last, "Display Name": record["name"],
                         "Email": record["email"], "Telephone": record["phone"], "City": record["locale"],
                         "Title": title, "Chamber": chamber.title(), "District": f"{chamber.title()} District {number}",
                         "Party": (person.get("politicalParty") or {}).get("name"), "Source ID": identity})
    roster.sort(key=lambda p: (p["last_name"], p["first_name"]))
    by_id = {p["sourceId"]: p for p in roster}
    for assignment in assignments:
        person = by_id[assignment["legislatorId"]]
        assignment["lawmaker"] = f"{person['last_name']}, {person['first_name']}"
    if conflicts:
        warnings.append("Conflicting singular leadership roles are omitted from generated leadership titles pending overrides.")
    if not standing:
        warnings.append("No standing committees returned; roster generation succeeded but assignments are not ready.")
    if not nonstanding:
        warnings.append("No nonstanding committees supplied/returned; no interim or conference assignments inferred.")

    report = {"schemaVersion": 1, "session": metadata, "legislators": len(roster),
              "membersWithPriorService": sum(len(p["sessions"]) > 1 for p in roster),
              "chambers": dict(collections.Counter(p["chamber"] for p in people)),
              "standingCommittees": len(standing), "assignments": len(assignments),
              "nonstandingCommittees": len(nonstanding), "ignoredDirectoryEntries": ignored_directory,
              "leadershipConflicts": conflicts, "committeesMissingMembers": missing_members,
              "committeesWithIncompleteMeetingDefaults": missing_schedules,
              "missingLawmakerFields": {key: [p["sourceId"] for p in roster if not p.get(key)]
                                        for key in ("locale", "phone", "email", "image_path")},
              "committeeTypesNeedingEditorialClassification": [r["sourceId"] for r in committee_rows if not r["type"]],
              "warnings": warnings, "promoted": False}
    return {"roster": roster, "official": official, "committees": committee_rows,
            "directory": committee_directory, "assignments": assignments,
            "lookup": legislator_lookup(people), "session": metadata, "report": report}


def write_csv(path, records, fields):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def export_inputs(sources, session_id, output, overrides=None, provenance=None, *, contacts_path=None):
    contacts = read_contacts(contacts_path) if contacts_path else {}
    bundle = build_inputs(sources, session_id, overrides, contacts=contacts)
    if output.is_symlink():
        raise ValueError("output must not be a symlink")
    output = output.resolve()
    marker = output / "session-inputs-report.json"
    if output.exists() and (not marker.is_file() or json.loads(marker.read_text()).get("session", {}).get("sessionId") != session_id):
        raise ValueError("refusing to replace a directory without a matching session-inputs report")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".session-inputs-", dir=output.parent))
    try:
        for label, value in sources.items():
            atomic_write_json(temporary / "raw" / f"{label}.json", value)
        for filename, key in [("legislator-roster.json", "roster"), ("committees.json", "directory"),
                              ("legislator-lookup.json", "lookup"), ("session-metadata.json", "session")]:
            atomic_write_json(temporary / filename, bundle[key])
        atomic_write_json(temporary / "state/legislators/list.json", rows(sources["legislators"], "legislators"))
        atomic_write_json(temporary / "state/legislators/lookup.json", bundle["lookup"])
        write_csv(temporary / "official-roster.csv", bundle["official"], ["First Name", "Last Name", "Display Name", "Email", "Telephone", "City", "Title", "Chamber", "District", "Party", "Source ID"])
        write_csv(temporary / "committees.csv", bundle["committees"], ["chamber", "committeeKey", "displayName", "usualDays", "usualTime", "type", "room", "sourceId", "sourceCommitteeType"])
        write_csv(temporary / "committee-assignments.csv", bundle["assignments"], ["committee", "lawmaker", "role", "legislatorId"])
        report = bundle["report"]
        report["sources"] = {name: {"origin": (provenance or {}).get(name),
                                    "sha256": hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
                             for name, value in sorted(sources.items())}
        atomic_write_json(temporary / "session-inputs-report.json", report)
        atomic_write_json(temporary / "applied-overrides.json", overrides or {})
        backup = None
        if output.exists():
            backup = Path(tempfile.mkdtemp(prefix=".previous-session-inputs-", dir=output.parent)) / "bundle"
            output.rename(backup)
        try:
            temporary.rename(output)
        except BaseException:
            if backup:
                backup.rename(output)
                backup.parent.rmdir()
            raise
        else:
            if backup:
                shutil.rmtree(backup.parent)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return report


def fetch_sources(session_id, api_root, cache_root):
    parsed = urlparse(api_root)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path not in {"", "/"} or parsed.query or parsed.fragment or parsed.username:
        raise ValueError("API root must be an HTTPS origin")
    api_root = api_root.rstrip("/")
    # Separate caches across hosts so beta responses cannot satisfy production requests.
    cache = HttpArtifactCache(cache_root / hashlib.sha256(api_root.encode()).hexdigest()[:16])
    sources, provenance = {}, {}

    def fetch(name, url, payload=None):
        value, _ = cache.fetch_json(f"sessions/{session_id}/session-inputs/{name}", url,
                                    method="POST" if payload is not None else "GET", payload=payload)
        if cache.metrics["staleFallbacks"]:
            raise ValueError("session-input acquisition used stale fallback; keeping previous output")
        sources[name], provenance[name] = value, url

    fetch("legislators", f"{api_root}/legislators/v1/legislators/search?limit=2000", {"sessionIds": [session_id]})
    metadata = session_metadata(rows(sources["legislators"], "legislators"), session_id)
    fetch("standing", f"{api_root}/committees/v1/standingCommittees/findBySessionId?sessionId={session_id}")
    fetch("nonstanding", f"{api_root}/committees/v1/nonStandingCommittees/findByLegislatureId?legislatureId={metadata['legislatureId']}")
    fetch("types", f"{api_root}/committees/v1/committeeTypes")
    fetch("directory", "https://www.legmt.gov/wp-json/legmt/v1/committees")
    return sources, provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", type=int, required=True)
    parser.add_argument("--fetch", action="store_true", help="Fetch sources instead of importing saved JSON")
    parser.add_argument("--api-root", default="https://api.legmt.gov")
    for name in SOURCE_NAMES:
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--overrides", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.session_id < 1:
        parser.error("--session-id must be positive")
    supplied = {name: getattr(args, name) for name in SOURCE_NAMES if getattr(args, name)}
    if args.fetch and supplied:
        parser.error("--fetch cannot be combined with source files")
    if not args.fetch and not {"legislators", "standing"}.issubset(supplied):
        parser.error("provide --legislators and --standing, or use --fetch")
    output = args.output or ROOT / ".pipeline-cache" / f"session-{args.session_id}" / "session-inputs"
    overrides_path = args.overrides or ROOT / "inputs" / "session-overrides" / f"session-{args.session_id}.json"
    if args.overrides or overrides_path.exists():
        overrides = json.loads(overrides_path.read_text())
    else:
        overrides = {}
    # Do not replace a directory containing the user's original sources/overrides.
    for path in [*supplied.values(), overrides_path]:
        if path.resolve().is_relative_to(output.resolve()):
            parser.error("source and override files must live outside the managed output directory")
    if args.fetch:
        sources, provenance = fetch_sources(args.session_id, args.api_root, ROOT / ".pipeline-cache/session-inputs-http")
    else:
        sources = {name: json.loads(path.read_text()) for name, path in supplied.items()}
        provenance = {name: str(path.resolve()) for name, path in supplied.items()}
    contacts_path = ROOT / "inputs/session-overrides" / f"session-{args.session_id}-contacts.csv"
    report = export_inputs(sources, args.session_id, output, overrides, provenance, contacts_path=contacts_path)
    print(f"Generated {report['legislators']} lawmakers, {report['standingCommittees']} standing committees, {report['assignments']} assignments")
    print(f"Leadership conflicts: {len(report['leadershipConflicts'])}; see {output / 'session-inputs-report.json'}")
    print(f"Review inputs: {output} (no release promotion)")


if __name__ == "__main__":
    main()
