from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packages.data.relationships import source_json, source_exists
from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_ROSTER = configured_input("lawmakerRoster")
DEFAULT_NAME_ALIASES = ROOT / "inputs" / "lawmakers" / "name-aliases.json"


def read_json(path: Path) -> Any:
    return source_json(path)


def normalize_name(value: str | None) -> str:
    return " ".join((value or "").split())


def split_name(value: str) -> tuple[str, str]:
    parts = normalize_name(value).split(" ")
    if len(parts) == 1:
        return parts[0], ""
    return " ".join(parts[:-1]), parts[-1]


def roster_key(first_name: str | None, last_name: str | None) -> tuple[str, str]:
    return normalize_name(first_name), normalize_name(last_name)


def roster_lookup(
    path: Path = DEFAULT_ROSTER,
    aliases_path: Path = DEFAULT_NAME_ALIASES,
) -> dict[tuple[str, str], dict[str, Any]]:
    if not source_exists(path):
        return {}
    roster = read_json(path)
    lookup = {
        roster_key(item.get("first_name"), item.get("last_name")): item
        for item in roster
        if isinstance(item, dict)
    }
    by_name = {
        normalize_name(item.get("name")): item
        for item in roster
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    if aliases_path.exists():
        aliases = read_json(aliases_path)
        if isinstance(aliases, dict):
            for source_name, roster_name in aliases.items():
                if not isinstance(source_name, str) or not isinstance(roster_name, str):
                    continue
                entry = by_name.get(normalize_name(roster_name))
                if entry:
                    lookup[split_name(source_name)] = entry
    return lookup


def load_legislator_lookup(state: Path = DEFAULT_STATE) -> dict[str, dict[str, Any]]:
    path = state / "legislators" / "lookup.json"
    if not source_exists(path):
        return {}
    lookup = read_json(path)
    return lookup if isinstance(lookup, dict) else {}


@dataclass(frozen=True)
class VoteBuildContext:
    legislators: dict[str, dict[str, Any]]
    roster: dict[tuple[str, str], dict[str, Any]]


def vote_build_context(state: Path = DEFAULT_STATE) -> VoteBuildContext:
    return VoteBuildContext(
        legislators=load_legislator_lookup(state),
        roster=roster_lookup(),
    )


def vote_option(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.upper()
    if normalized.startswith("YES"):
        return "Y"
    if normalized.startswith("NO"):
        return "N"
    if normalized.startswith("ABSENT"):
        return "A"
    if normalized.startswith("EXCUSED"):
        return "E"
    return normalized[:1]


def district_label(district: dict[str, Any] | None) -> str | None:
    if not isinstance(district, dict):
        return None
    chamber = district.get("chamber")
    number = district.get("number")
    if chamber == "HOUSE":
        return f"HD {number}"
    if chamber == "SENATE":
        return f"SD {number}"
    return str(number) if number is not None else None


def enrich_legislator_vote(
    vote: dict[str, Any],
    *,
    legislators: dict[str, dict[str, Any]],
    roster: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    legislator_id = vote.get("legislatorId") or (vote.get("membership") or {}).get("legislatorId")
    raw_option = vote.get("voteType") or vote.get("committeeVote")
    option = vote_option(raw_option)
    if legislator_id is None or option is None:
        return None

    legislator = legislators.get(str(legislator_id), {})
    first_name = legislator.get("firstName") or ""
    last_name = legislator.get("lastName") or ""
    roster_entry = roster.get(roster_key(first_name, last_name), {})
    return {
        "option": option,
        "name": roster_entry.get("name") or normalize_name(legislator.get("name") or f"{first_name} {last_name}"),
        "lastName": last_name,
        "party": legislator.get("party"),
        "locale": roster_entry.get("locale"),
        "district": roster_entry.get("district") or district_label(legislator.get("district")),
    }


def vote_counts(votes: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    count = {"Y": 0, "N": 0}
    gop = {"Y": 0, "N": 0, "A": 0, "E": 0, "O": 0}
    dem = {"Y": 0, "N": 0, "A": 0, "E": 0, "O": 0}
    for vote in votes:
        option = vote.get("option")
        if option in count:
            count[option] += 1
        if vote.get("party") == "R" and option in gop:
            gop[option] += 1
        if vote.get("party") == "D" and option in dem:
            dem[option] += 1
    return count, gop, dem


def status_chamber(status: dict[str, Any]) -> str:
    chamber = ((status.get("billStatusCode") or {}).get("chamber") or "unknown").lower()
    return chamber


def status_sequence(status: dict[str, Any], source: dict[str, Any]) -> str | None:
    system_id = source.get("systemId") or ((source.get("vote") or {}).get("systemId"))
    if isinstance(system_id, dict) and system_id.get("chamber") and system_id.get("sequence"):
        return f"{system_id['chamber'][0]}{system_id['sequence']}"
    status_code = status.get("billStatusCode") or {}
    chamber = status_code.get("chamber")
    category = status_code.get("billProgressCategory") or {}
    if chamber and category.get("id") is not None:
        return f"{chamber[0]}{category['id']}"
    return None


def build_vote_object(
    *,
    bill: str,
    date: str | None,
    action_description: str,
    status: dict[str, Any],
    source: dict[str, Any],
    source_type: str,
    session_id: int,
    legislators: dict[str, dict[str, Any]],
    roster: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    raw_votes = source.get("legislatorVotes") or []
    ballots_by_id = {}
    for vote in raw_votes:
        ballot = enrich_legislator_vote(vote, legislators=legislators, roster=roster)
        if ballot is None:
            continue
        legislator_id = str(vote.get("legislatorId") or (vote.get("membership") or {}).get("legislatorId"))
        previous = ballots_by_id.get(legislator_id)
        if previous and previous != ballot:
            raise ValueError(f"Conflicting ballots for legislator {legislator_id}: {bill}, status {status.get('id')}")
        # Some source committee records repeat an identical member/ballot.
        ballots_by_id[legislator_id] = ballot
    enriched = list(ballots_by_id.values())
    if not enriched:
        return None
    count, gop, dem = vote_counts(enriched)
    vote_type = "committee" if source_type == "executive-action" and "Taken from Committee" not in action_description else "floor"
    return {
        "bill": bill,
        "date": date,
        "type": vote_type,
        "voteLocation": vote_type,
        "seqNumber": status_sequence(status, source),
        "voteChamber": status_chamber(status),
        "session": str((source.get("vote") or {}).get("sessionId") or source.get("sessionId") or session_id),
        "thresholdRequired": "simple",
        "count": count,
        "gopCount": gop,
        "demCount": dem,
        "motionPassed": count["Y"] > count["N"],
        "gopSupported": gop["Y"] > gop["N"],
        "demSupported": dem["Y"] > dem["N"],
        "votes": enriched,
    }


def source_vote_index(
    *,
    state: Path,
    session_id: int,
    bill_key: str,
    bill: str,
    status_by_id: dict[int, dict[str, Any]],
    action_descriptions_by_status_id: dict[int, str],
    action_dates_by_status_id: dict[int, str | None],
    context: VoteBuildContext | None = None,
) -> dict[int, dict[str, Any]]:
    context = context or vote_build_context(state)
    index: dict[int, dict[str, Any]] = {}

    # New API schema links status -> vote; vote -> billStatus is deprecated.
    status_by_vote_id = {
        item["vote"]["id"]: status_id for status_id, item in status_by_id.items()
        if isinstance(item.get("vote"), dict) and type(item["vote"].get("id")) is int
    }
    votes_path = state / "sessions" / str(session_id) / "votes" / f"{bill_key}.json"
    if source_exists(votes_path):
        for source in read_json(votes_path):
            motion = source.get("motion")
            if isinstance(motion, str) and "indefinitely postpone" in motion.lower():
                continue
            status_id = (source.get("billStatus") or {}).get("id")
            if status_id not in status_by_id:
                status_id = status_by_vote_id.get(source.get("id"))
            status = status_by_id.get(status_id)
            if not isinstance(status_id, int) or not status:
                continue
            vote = build_vote_object(
                bill=bill,
                date=action_dates_by_status_id.get(status_id),
                action_description=action_descriptions_by_status_id.get(status_id, ""),
                status=status,
                source=source,
                source_type="floor-vote",
                session_id=session_id,
                legislators=context.legislators,
                roster=context.roster,
            )
            if vote:
                index[status_id] = vote

    executive_path = state / "sessions" / str(session_id) / "executive-actions" / f"{bill_key}.json"
    if source_exists(executive_path):
        for source in read_json(executive_path):
            status_id = source.get("billStatusId")
            status = status_by_id.get(status_id)
            if not isinstance(status_id, int) or not status or not source.get("legislatorVotes"):
                continue
            vote = build_vote_object(
                bill=bill,
                date=action_dates_by_status_id.get(status_id),
                action_description=action_descriptions_by_status_id.get(status_id, ""),
                status=status,
                source=source,
                source_type="executive-action",
                session_id=session_id,
                legislators=context.legislators,
                roster=context.roster,
            )
            if vote:
                index.setdefault(status_id, vote)

    return index
