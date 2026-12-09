"""Join official hearing schedules to actions, preserving times and cancellations."""
from datetime import datetime
from zoneinfo import ZoneInfo


def local_time(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return moment.astimezone(ZoneInfo("America/Denver")).replace(tzinfo=None) if moment.tzinfo else moment


def merge_hearings(actions, statuses, hearings, record, session_id, committee_names):
    identifier = f"{record['billType']['code']} {record['billNumber']}"
    prefix = identifier.replace(' ', '')
    chronology = {f"{prefix}-{i:04d}": local_time(s["timeStamp"])
                  for i, s in enumerate(statuses, 1) if s.get("timeStamp")}
    linked = {s.get("scheduledBillHearingId"): f"{prefix}-{i:04d}"
              for i, s in enumerate(statuses, 1) if s.get("scheduledBillHearingId") is not None}
    seen = set()
    for hearing in hearings:
        identity = hearing.get("id")
        meeting = hearing.get("committeeMeeting") or {}
        committee = meeting.get("standingCommittee") or {}
        if type(identity) is not int or identity in seen or hearing.get("billId") != record.get("id"):
            raise ValueError(f"{identifier}: invalid/duplicate hearing identity or wrong bill")
        seen.add(identity)
        if committee.get("sessionId") != session_id or committee.get("chamber") not in {"HOUSE", "SENATE", "JOINT"}:
            raise ValueError(f"{identifier}: hearing committee has wrong session/chamber")
        timestamp = meeting.get("meetingTime")
        moment = local_time(timestamp)
        canceled = False
        for label in [hearing.get("status"), meeting.get("status")]:
            if label is None:
                continue
            if not isinstance(label, str) or label.upper() not in {"CANCELED", "CANCELLED", "SCHEDULED", "ACTIVE", "COMPLETED", "HELD"}:
                raise ValueError(f"{identifier}: unknown hearing status {label!r}")
            canceled |= label.upper() in {"CANCELED", "CANCELLED"}
        title = committee_names.get(committee.get("id"))
        if not title:
            name = ((committee.get("committeeDetails") or {}).get("committeeCode") or {}).get("name")
            if not name:
                raise ValueError(f"{identifier}: hearing committee name is missing")
            title = name.replace("(H) ", "House ").replace("(S) ", "Senate ")
        date = moment.strftime("%m/%d/%Y")
        action = next((a for a in actions if a["id"] == linked.get(identity)), None)
        if action is None:
            candidates = [a for a in actions if a.get("hearing") and not a.get("committeeHearingTime")
                          and a.get("committee") == title and a.get("date") == date]
            if len(candidates) == 1:
                action = candidates[0]
        if action is None:
            action = {"id": f"{prefix}-hearing-{identity}", "bill": identifier,
                      "recordings": [], "transcriptUrl": None, "vote": None, "isMajor": True}
            actions.append(action)
        action.update(date=date, committeeHearingTime=timestamp, committeeHearingLocation=meeting.get("location"),
                      committee=title, billHolder=committee["chamber"].lower(), hearing=not canceled,
                      description="Hearing Canceled" if canceled else "Hearing",
                      key="Hearing Canceled" if canceled else "Hearing")
        chronology[action["id"]] = moment
    return sorted(actions, key=lambda action: (chronology.get(action["id"], datetime.min), action["id"]))
