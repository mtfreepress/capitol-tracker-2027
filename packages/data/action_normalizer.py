from __future__ import annotations

import argparse
import collections
import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from packages.data.relationships import source_json, source_exists
from packages.data.rules import ACTIONS
from packages.data.source_status import action_name
from packages.data.hearings import merge_hearings
from packages.data.vote_builder import VoteBuildContext, source_vote_index, vote_build_context
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config, configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_LEGACY = ROOT / "src" / "data"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "action-parity.json"
DEFAULT_COMMITTEE_INPUTS = configured_input("committeeDirectory", default=ROOT / "inputs/committees/committees.json")
GOVERNOR_ACTIONS = {
    "Transmitted to Governor",
    "Signed by Governor",
    "Vetoed by Governor",
    "Returned with Governor's Proposed Amendments",
    "Veto Override Vote Mail Poll in Progress",
    "Veto Override Failed in Legislature",
}
DESCRIPTION_HOLDERS = {
    "Chapter Number Assigned": "sos",
    "Returned to House": "house",
    "Returned to Senate": "senate",
    "Signed by President": "senate",
    "Signed by Speaker": "house",
}
COMMITTEE_ALIASES = {
    23: "Senate Business, Labor and Economic Affairs",
    25: "Senate Energy, Technology and Federal Relations",
    27: "Senate Finance and Claims",
    38: "Joint Appropriations Section F — Long-Range Planning",
    39: "Joint Appropriations Section D — Judicial Branch, Law Enforcement and Justice",
    40: "Joint Appropriations Section C — Natural Resources and Transportation",
    41: "Joint Appropriations Section B — Health and Human Services",
    42: "Joint Appropriations Section A — General Government",
    43: "Joint Appropriations Section E — Education",
}
def action_flag_weight(action: dict[str, Any]) -> int:
    return sum(1 for key, value in action.items() if key != "key" and value is not None)


def build_action_flags_by_description() -> dict[str, dict[str, Any]]:
    flags: dict[str, dict[str, Any]] = {}
    for action in ACTIONS:
        key = action["key"]
        existing = flags.get(key)
        if existing is None or action_flag_weight(action) > action_flag_weight(existing):
            flags[key] = action
    return flags


ACTION_FLAGS_BY_DESCRIPTION = build_action_flags_by_description()
DEDUPLICATE_IF_VOTED_DESCRIPTIONS = {
    "Tabled in Committee",
    "Taken from Table in Committee",
}


def read_json(path: Path) -> Any:
    return source_json(path)


def action_file(legacy: Path, identifier: str) -> Path:
    return legacy / "bills" / f"{identifier.replace(' ', '-')}-actions.json"


def action_id_prefix(identifier: str) -> str:
    return identifier.replace(" ", "").replace("-", "")


def parse_timestamp(value: str | None) -> datetime:
    if not value:
        return datetime.min
    return datetime.fromisoformat(value)


def format_date(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        return f"{value[5:7]}/{value[8:10]}/{value[:4]}"
    return parse_timestamp(value).strftime("%m/%d/%Y")


def clean_status_name(name: str) -> tuple[str | None, str]:
    match = re.match(r"^\(([^)]+)\)\s*(.*)$", name)
    if not match:
        return None, name
    return match.group(1), match.group(2)


def bill_holder(prefix: str | None, description: str) -> str | None:
    if description in DESCRIPTION_HOLDERS:
        return DESCRIPTION_HOLDERS[description]
    if description in GOVERNOR_ACTIONS:
        return "governor"
    if prefix == "LC":
        return "sponsor" if description == "Draft Delivered to Requester" else "drafter"
    if prefix == "H":
        return "house"
    if prefix == "S":
        return "senate"
    return None


def clean_input_committee_title(title: str) -> str:
    title = html.unescape(title)
    match = re.match(r"^\(([A-Z])\)\s*(.*)$", title)
    if match:
        chamber = {"H": "House", "S": "Senate"}.get(match.group(1), match.group(1))
        return f"{chamber} {match.group(2)}"
    return title


def load_committee_names(legacy: Path | None = None, committee_inputs: Path = DEFAULT_COMMITTEE_INPUTS) -> dict[int, str]:
    path = legacy / "committees.json" if legacy is not None else None
    names: dict[int, str] = {}
    if committee_inputs.exists():
        for committee in read_json(committee_inputs):
            try:
                committee_id = int(committee["committee_id"])
            except (KeyError, TypeError, ValueError):
                continue
            title = committee.get("title")
            if isinstance(title, str):
                names.setdefault(committee_id, clean_input_committee_title(title))

    if path is None or not path.exists():
        return {**names, **COMMITTEE_ALIASES}
    for committee in read_json(path):
        if (
            isinstance(committee, dict)
            and isinstance(committee.get("id"), int)
            and isinstance(committee.get("name"), str)
        ):
            names[committee["id"]] = committee["name"]
    names.update(COMMITTEE_ALIASES)
    return names


def bill_identifier_from_state(record: dict[str, Any]) -> str:
    bill_type = (record.get("billType") or {}).get("code")
    bill_number = record.get("billNumber")
    if not bill_type or bill_number is None:
        raise ValueError("state bill record missing billType.code or billNumber")
    return f"{bill_type} {bill_number}"


def normalize_action(
    *,
    identifier: str,
    index: int,
    status: dict[str, Any],
    committee_names: dict[int, str],
) -> dict[str, Any]:
    raw_name = action_name(status)
    prefix, description = clean_status_name(raw_name)
    committee_id = status.get("standingCommitteeId")
    committee = committee_names.get(committee_id) if isinstance(committee_id, int) else None
    holder = bill_holder(prefix, description)
    action_flags = dict(ACTION_FLAGS_BY_DESCRIPTION.get(description, {"key": description}))
    return {
        "id": f"{action_id_prefix(identifier)}-{index:04d}",
        "bill": identifier,
        "date": format_date(status.get("timeStamp")),
        "committeeHearingTime": None,
        "description": description,
        "billHolder": holder,
        "committee": committee,
        "recordings": [],
        "transcriptUrl": None,
        "key": description,
        "inDrafting": True if holder == "drafter" else None,
        "vote": None,
        **action_flags,
    }


def is_duplicate_committee_vote_candidate(action: dict[str, Any]) -> bool:
    description = action.get("description") or ""
    return description in DEDUPLICATE_IF_VOTED_DESCRIPTIONS


def drop_unvoted_duplicate_committee_actions(
    actions: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Drop duplicate no-vote committee rows when the source has a voted twin.

    The state source commonly emits a status row and a matching executive-action
    row for the same committee/date/motion. When only one of those rows carries
    vote detail, the no-vote row is redundant for the UI. Multiple vote-bearing
    rows are preserved because they can represent distinct motions with the same
    display label.
    """

    groups: dict[tuple[Any, Any, Any], list[int]] = {}
    for index, action in enumerate(actions):
        if not is_duplicate_committee_vote_candidate(action):
            continue
        key = (action.get("date"), action.get("description"), action.get("committee"))
        groups.setdefault(key, []).append(index)

    drop: set[int] = set()
    for indexes in groups.values():
        if len(indexes) <= 1:
            continue
        has_vote = any(actions[index].get("vote") for index in indexes)
        if not has_vote:
            continue
        for index in indexes:
            if not actions[index].get("vote"):
                drop.add(index)

    if not drop:
        return actions
    return [action for index, action in enumerate(actions) if index not in drop]


def drop_duplicate_display_actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, Any, Any]] = set()
    filtered: list[dict[str, Any]] = []
    for action in actions:
        if action.get("vote"):
            filtered.append(action)
            continue
        key = (
            action.get("date"),
            action.get("description"),
            action.get("billHolder"),
            action.get("committee"),
            bool(action.get("inDrafting")),
            action.get("committeeHearingTime"),
        )
        if key in seen:
            continue
        seen.add(key)
        filtered.append(action)
    return filtered


def normalize_actions_for_bill(
    record: dict[str, Any],
    *,
    committee_names: dict[int, str],
    state: Path | None = None,
    session_id: int | None = None,
    vote_context: VoteBuildContext | None = None,
) -> list[dict[str, Any]]:
    identifier = bill_identifier_from_state(record)
    bill_key = identifier.replace(" ", "-")
    statuses = (record.get("draft") or {}).get("billStatuses") or []
    if not isinstance(statuses, list):
        raise ValueError(f"{identifier} draft.billStatuses must be an array")
    sorted_statuses = sorted(
        statuses,
        key=lambda status: (
            parse_timestamp(status.get("timeStamp")),
            status.get("id") or 0,
        ),
    )
    actions = [
        normalize_action(
            identifier=identifier,
            index=index,
            status=status,
            committee_names=committee_names,
        )
        for index, status in enumerate(sorted_statuses, start=1)
    ]
    if state is not None and session_id is not None:
        status_by_id = {
            status["id"]: status
            for status in sorted_statuses
            if isinstance(status.get("id"), int)
        }
        descriptions_by_status_id = {
            status["id"]: action["description"]
            for status, action in zip(sorted_statuses, actions, strict=False)
            if isinstance(status.get("id"), int)
        }
        dates_by_status_id = {
            status["id"]: action["date"]
            for status, action in zip(sorted_statuses, actions, strict=False)
            if isinstance(status.get("id"), int)
        }
        votes_by_status_id = source_vote_index(
            state=state,
            session_id=session_id,
            bill_key=bill_key,
            bill=identifier,
            status_by_id=status_by_id,
            action_descriptions_by_status_id=descriptions_by_status_id,
            action_dates_by_status_id=dates_by_status_id,
            context=vote_context,
        )
        for status, action in zip(sorted_statuses, actions, strict=False):
            status_id = status.get("id")
            if isinstance(status_id, int) and status_id in votes_by_status_id:
                vote = dict(votes_by_status_id[status_id])
                vote["action"] = action["id"]
                vote["motion"] = action["description"]
                vote.setdefault("voteUrl", None)
                action["vote"] = vote
        actions = drop_unvoted_duplicate_committee_actions(actions)
        hearings_path = state / "sessions" / str(session_id) / "hearings" / f"{bill_key}.json"
        if source_exists(hearings_path):
            actions = merge_hearings(actions, sorted_statuses, read_json(hearings_path), record, session_id, committee_names)
    actions = drop_duplicate_display_actions(actions)
    return actions


def read_optional_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return read_json(path)


def source_vote_status_ids(
    *,
    state: Path,
    session_id: int,
    bill_key: str,
) -> set[int]:
    votes = read_optional_json(
        state / "sessions" / str(session_id) / "votes" / f"{bill_key}.json",
        [],
    )
    executive_actions = read_optional_json(
        state / "sessions" / str(session_id) / "executive-actions" / f"{bill_key}.json",
        [],
    )
    status_ids: set[int] = set()
    if isinstance(votes, list):
        for vote in votes:
            motion = vote.get("motion") if isinstance(vote, dict) else None
            if isinstance(motion, str) and "indefinitely postpone" in motion.lower():
                continue
            status_id = ((vote.get("billStatus") or {}).get("id")) if isinstance(vote, dict) else None
            if isinstance(status_id, int):
                status_ids.add(status_id)
    if isinstance(executive_actions, list):
        for action in executive_actions:
            if not isinstance(action, dict) or not action.get("legislatorVotes"):
                continue
            status_id = action.get("billStatusId")
            if isinstance(status_id, int):
                status_ids.add(status_id)
    return status_ids


def generated_vote_status_ids(record: dict[str, Any]) -> set[int]:
    statuses = (record.get("draft") or {}).get("billStatuses") or []
    if not isinstance(statuses, list):
        return set()
    return {
        status["id"]
        for status in statuses
        if isinstance(status, dict)
        and isinstance(status.get("id"), int)
        and status.get("id") in source_vote_status_ids_from_status(status)
    }


def source_vote_status_ids_from_status(status: dict[str, Any]) -> set[int]:
    ids: set[int] = set()
    if status.get("vote"):
        status_id = status.get("id")
        if isinstance(status_id, int):
            ids.add(status_id)
    executive_action_id = status.get("executiveActionId")
    if executive_action_id is not None:
        status_id = status.get("id")
        if isinstance(status_id, int):
            ids.add(status_id)
    return ids


def legacy_vote_action_count(actions: list[dict[str, Any]]) -> int:
    return sum(1 for action in actions if isinstance(action, dict) and action.get("vote"))


def vote_source_parity_examples(
    *,
    state: Path,
    session_id: int,
    bill_key: str,
    legacy_rows: list[dict[str, Any]],
    record: dict[str, Any],
) -> tuple[int, int, int]:
    source_status_ids = source_vote_status_ids(
        state=state,
        session_id=session_id,
        bill_key=bill_key,
    )
    status_vote_ids = generated_vote_status_ids(record)
    source_or_status_vote_ids = source_status_ids | status_vote_ids
    return (
        legacy_vote_action_count(legacy_rows),
        len(source_status_ids),
        len(source_or_status_vote_ids),
    )


def action_signature(action: dict[str, Any]) -> tuple[Any, ...]:
    return (
        action.get("date"),
        action.get("description"),
        action.get("billHolder"),
        action.get("committee"),
        bool(action.get("inDrafting")),
    )


def compare_actions(
    *,
    state: Path,
    legacy: Path,
    session_id: int,
    limit_examples: int = 50,
) -> dict[str, Any]:
    records_root = state / "sessions" / str(session_id) / "bills" / "records"
    if not records_root.exists():
        raise FileNotFoundError(f"missing state bill records: {records_root}")

    committee_names = load_committee_names(legacy)
    vote_context = vote_build_context(state)
    compared = 0
    exact = 0
    count_matches = 0
    count_match_signature_mismatches = 0
    signature_matches = 0
    generated_actions = 0
    legacy_actions = 0
    examples = []
    mismatch_fields: collections.Counter[str] = collections.Counter()
    description_mismatches: collections.Counter[str] = collections.Counter()
    count_differences: collections.Counter[int] = collections.Counter()
    vote_source_differences: collections.Counter[int] = collections.Counter()
    vote_source_or_status_differences: collections.Counter[int] = collections.Counter()
    vote_source_matches = 0
    vote_source_or_status_matches = 0
    bills_with_legacy_votes = 0
    vote_source_examples = []

    for path in sorted(records_root.glob("*.json")):
        record = read_json(path)
        identifier = bill_identifier_from_state(record)
        bill_key = identifier.replace(" ", "-")
        legacy_path = action_file(legacy, identifier)
        if not legacy_path.exists():
            continue
        generated = normalize_actions_for_bill(
            record,
            committee_names=committee_names,
            state=state,
            session_id=session_id,
            vote_context=vote_context,
        )
        legacy_rows = read_json(legacy_path)
        compared += 1
        generated_actions += len(generated)
        legacy_actions += len(legacy_rows)
        count_differences[len(generated) - len(legacy_rows)] += 1

        generated_signatures = [action_signature(action) for action in generated]
        legacy_signatures = [action_signature(action) for action in legacy_rows]
        if len(generated) == len(legacy_rows):
            count_matches += 1
        if generated_signatures == legacy_signatures:
            signature_matches += 1
        signatures_match = generated_signatures == legacy_signatures
        if generated == legacy_rows:
            exact += 1
        legacy_vote_count, source_vote_count, source_or_status_vote_count = (
            vote_source_parity_examples(
                state=state,
                session_id=session_id,
                bill_key=bill_key,
                legacy_rows=legacy_rows,
                record=record,
            )
        )
        if legacy_vote_count:
            bills_with_legacy_votes += 1
            source_difference = source_vote_count - legacy_vote_count
            source_or_status_difference = source_or_status_vote_count - legacy_vote_count
            vote_source_differences[source_difference] += 1
            vote_source_or_status_differences[source_or_status_difference] += 1
            if source_difference == 0:
                vote_source_matches += 1
            if source_or_status_difference == 0:
                vote_source_or_status_matches += 1
            if source_difference != 0 and len(vote_source_examples) < limit_examples:
                vote_source_examples.append(
                    {
                        "bill": identifier,
                        "legacyVoteActions": legacy_vote_count,
                        "sourceVoteStatusIds": source_vote_count,
                        "sourceOrStatusVoteStatusIds": source_or_status_vote_count,
                        "sourceDifference": source_difference,
                        "sourceOrStatusDifference": source_or_status_difference,
                    }
                )
        if len(generated) == len(legacy_rows) and not signatures_match:
            count_match_signature_mismatches += 1
        if not signatures_match:
            first_difference = next(
                (
                    index
                    for index, pair in enumerate(
                        zip(generated_signatures, legacy_signatures, strict=False)
                    )
                    if pair[0] != pair[1]
                ),
                min(len(generated_signatures), len(legacy_signatures)),
            )
            generated_example = (
                generated[first_difference]
                if first_difference < len(generated)
                else None
            )
            legacy_example = (
                legacy_rows[first_difference]
                if first_difference < len(legacy_rows)
                else None
            )
            if generated_example and legacy_example:
                for field in (
                    "date",
                    "description",
                    "billHolder",
                    "committee",
                    "inDrafting",
                ):
                    if generated_example.get(field) != legacy_example.get(field):
                        mismatch_fields[field] += 1
                if generated_example.get("description") != legacy_example.get("description"):
                    description_mismatches[
                        f"{generated_example.get('description')} -> {legacy_example.get('description')}"
                    ] += 1
            elif generated_example or legacy_example:
                mismatch_fields["count"] += 1
            if len(examples) < limit_examples:
                examples.append(
                    {
                        "bill": identifier,
                        "generatedCount": len(generated),
                        "legacyCount": len(legacy_rows),
                        "firstDifference": first_difference,
                        "generated": generated_example,
                        "legacy": legacy_example,
                    }
                )

    return {
        "schemaVersion": 1,
        "sessionId": session_id,
        "counts": {
            "billsCompared": compared,
            "generatedActions": generated_actions,
            "legacyActions": legacy_actions,
            "exactBillMatches": exact,
            "countMatches": count_matches,
            "countMatchSignatureMismatches": count_match_signature_mismatches,
            "signatureMatches": signature_matches,
            "examples": len(examples),
        },
        "voteSources": {
            "billsWithLegacyVotes": bills_with_legacy_votes,
            "sourceStatusIdMatches": vote_source_matches,
            "sourceOrStatusStatusIdMatches": vote_source_or_status_matches,
            "sourceStatusIdCoverage": (
                vote_source_matches / bills_with_legacy_votes
                if bills_with_legacy_votes
                else 0
            ),
            "sourceOrStatusStatusIdCoverage": (
                vote_source_or_status_matches / bills_with_legacy_votes
                if bills_with_legacy_votes
                else 0
            ),
            "sourceDifferences": [
                {"difference": difference, "bills": count}
                for difference, count in vote_source_differences.most_common()
            ],
            "sourceOrStatusDifferences": [
                {"difference": difference, "bills": count}
                for difference, count in vote_source_or_status_differences.most_common()
            ],
            "examples": vote_source_examples,
        },
        "coverage": {
            "countMatches": count_matches / compared if compared else 0,
            "signatureMatches": signature_matches / compared if compared else 0,
            "exactBillMatches": exact / compared if compared else 0,
        },
        "mismatchFields": dict(sorted(mismatch_fields.items())),
        "descriptionMismatches": [
            {"pair": pair, "count": count}
            for pair, count in description_mismatches.most_common(25)
        ],
        "countDifferences": [
            {"difference": difference, "bills": count}
            for difference, count in count_differences.most_common()
        ],
        "examples": examples,
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a legacy UI-action smoke comparison for locally normalized bill actions"
    )
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    config = load_session_config(arguments.session_config)
    report = compare_actions(
        state=arguments.state,
        legacy=arguments.legacy,
        session_id=config.session_id,
    )
    write_report(arguments.output, report)
    counts = report["counts"]
    print(
        "Action legacy smoke comparison: "
        f"{counts['signatureMatches']}/{counts['billsCompared']} bills match "
        "on date/description/holder/committee/drafting signature; "
        f"{counts['countMatches']} match on action count"
    )
    print(f"Action smoke report: {arguments.output}")


if __name__ == "__main__":
    main()
