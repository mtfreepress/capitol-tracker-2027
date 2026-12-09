"""Acquire requester names and official deadline/calendar reference data."""
from datetime import date

from packages.interface.acquire import atomic_write_json
from packages.interface.cache import HttpArtifactCache
from packages.interface.session_inputs import rows


def build_lookup(sources, roster, session_id):
    names = {"LEGISLATOR": {str(p["sourceId"]): p["name"] for p in roster}}
    for kind, source in [("STANDING_COMMITTEE", "standing"), ("NON_STANDING_COMMITTEE", "requesterCommittees")]:
        records = rows(sources[source], source)
        lookup = {str(p["id"]): (p.get("committeeDetails") or {}).get("committeeCode", {}).get("name") for p in records}
        for p in records:
            code = (p.get("committeeDetails") or {}).get("committeeCode") or {}
            for identity in (code.get("id"), code.get("code")):
                if identity is not None:
                    lookup.setdefault(str(identity), code.get("name"))
        names[kind] = lookup
    organizations = {str(p["id"]): p["name"] for p in rows(sources["organizations"], "organizations")}
    for kind in ("ORGANIZATION", "AGENCY", "AGENCY_ON_BEHALF_OF_NON_STANDING_COMMITTEE", "AGENCY_ON_BEHALF_OF_STANDING_COMMITTEE"):
        names[kind] = organizations
    names["ELECTED_OFFICIAL_POSITION"] = {str(p["id"]): p["name"] for p in rows(sources["elected"], "elected positions")}
    days = {}
    for day in rows(sources["calendarDays"], "legislative calendar days"):
        if (day.get("session") or {}).get("id") != session_id or day.get("calendarDay") in days:
            raise ValueError("Calendar reference has duplicate days or wrong session")
        value = day["calendarDate"]
        date.fromisoformat(value)
        days[day["calendarDay"]] = value
    deadlines = {}
    for code in rows(sources["deadlineCodes"], "deadline codes"):
        deadlines[str(code["id"])] = {"deadlineCategory": code["description"],
            "transmittalDeadline": days.get(code.get("transmitOffsetDay")),
            "secondHouseReturnIfAmendedDeadline": days.get(code.get("returnOffsetDay"))}
    return {"sessionId": session_id, "requesters": names, "deadlines": deadlines}


def acquire(state, config, sources, roster):
    cache = HttpArtifactCache(state / "http")
    root = "https://api.legmt.gov"
    extra = dict(sources)
    def fetch(key, endpoint):
        value, _ = cache.fetch_json(f"sessions/{config.session_id}/references/{key}", root + endpoint)
        if cache.metrics["staleFallbacks"]:
            raise ValueError("Reference acquisition used stale fallback")
        return rows(value, key)
    extra["organizations"] = fetch("organizations", "/legislators/v1/organizations")
    extra["elected"] = fetch("elected", "/legislators/v1/electedOfficialPositions")
    extra["deadlineCodes"] = fetch("deadlineCodes", "/legislators/v1/deadlineCodes")
    extra["calendarDays"] = fetch("calendarDays", f"/legislators/v1/legislativeCalendarDays/findBySessionId?sessionId={config.session_id}")
    # Earlier legislatures supply requester labels only, never current membership.
    legislatures = {m["session"]["legislature"]["id"] for p in rows(sources["legislators"], "legislators")
                    for m in p.get("sessionMemberships", []) if (m.get("session") or {}).get("legislature")}
    committees = {}
    for legislature in sorted(legislatures):
        records = rows(sources["nonstanding"], "nonstanding") if legislature == config.legislature_id else fetch(
            f"requesterCommittees/{legislature}", f"/committees/v1/nonStandingCommittees/findByLegislatureId?legislatureId={legislature}")
        for p in records:
            if p.get("legislatureId") != legislature:
                raise ValueError("Requester committee reference has wrong legislature")
            if p["id"] in committees and committees[p["id"]] != p:
                raise ValueError("Requester committee IDs are ambiguous across legislatures")
            committees[p["id"]] = p
    extra["requesterCommittees"] = list(committees.values())
    lookup = build_lookup(extra, roster, config.session_id)
    output = state / "sessions" / str(config.session_id)
    atomic_write_json(output / "reference-sources.json", {k: extra[k] for k in ("organizations", "elected", "deadlineCodes", "calendarDays", "requesterCommittees")})
    atomic_write_json(output / "references.json", lookup)
    return lookup
