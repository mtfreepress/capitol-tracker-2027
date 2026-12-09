from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any

from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_LEGACY = ROOT / "src" / "data"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "vote-coverage.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def legacy_vote_inventory(legacy: Path) -> dict[str, Any]:
    vote_actions = 0
    vote_types: collections.Counter[str] = collections.Counter()
    descriptions: collections.Counter[str] = collections.Counter()
    votes_by_bill: collections.Counter[str] = collections.Counter()
    vote_types_by_bill: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    bills_with_votes: set[str] = set()
    action_files = 0
    for path in sorted((legacy / "bills").glob("*-actions.json")):
        action_files += 1
        bill = path.stem.replace("-actions", "").replace("-", " ")
        for action in read_json(path):
            vote = action.get("vote")
            if not vote:
                continue
            vote_actions += 1
            bills_with_votes.add(bill)
            vote_type = str(vote.get("type") or "unknown")
            votes_by_bill[bill] += 1
            vote_types[str(vote_type)] += 1
            vote_types_by_bill[bill][vote_type] += 1
            descriptions[str(action.get("description") or "unknown")] += 1

    return {
        "actionFiles": action_files,
        "voteActions": vote_actions,
        "billsWithVotes": len(bills_with_votes),
        "voteTypes": dict(vote_types),
        "votesByBill": dict(votes_by_bill),
        "voteTypesByBill": {
            bill: dict(counter) for bill, counter in sorted(vote_types_by_bill.items())
        },
        "topDescriptions": [
            {"description": description, "count": count}
            for description, count in descriptions.most_common(25)
        ],
    }


def acquired_vote_inventory(state: Path, session_id: int) -> dict[str, Any]:
    root = state / "sessions" / str(session_id) / "votes"
    files = sorted(root.glob("*.json")) if root.exists() else []
    executive_root = state / "sessions" / str(session_id) / "executive-actions"
    executive_files = sorted(executive_root.glob("*.json")) if executive_root.exists() else []
    records = 0
    non_empty = 0
    examples = []
    votes_by_bill: dict[str, int] = {}
    for path in files:
        votes = read_json(path)
        if not isinstance(votes, list):
            continue
        bill = path.stem.replace("-", " ")
        records += len(votes)
        votes_by_bill[bill] = len(votes)
        if votes:
            non_empty += 1
            if len(examples) < 10:
                examples.append({"bill": bill, "votes": len(votes)})
    executive_action_records = 0
    executive_actions_with_votes = 0
    executive_action_legislator_votes = 0
    executive_actions_by_bill: dict[str, int] = {}
    executive_actions_with_votes_by_bill: dict[str, int] = {}
    for path in executive_files:
        actions = read_json(path)
        if not isinstance(actions, list):
            continue
        bill = path.stem.replace("-", " ")
        with_votes = sum(1 for action in actions if action.get("legislatorVotes"))
        legislator_votes = sum(len(action.get("legislatorVotes") or []) for action in actions)
        executive_action_records += len(actions)
        executive_actions_with_votes += with_votes
        executive_action_legislator_votes += legislator_votes
        executive_actions_by_bill[bill] = len(actions)
        executive_actions_with_votes_by_bill[bill] = with_votes
    source_votes_by_bill = {
        bill: votes_by_bill.get(bill, 0) + executive_actions_with_votes_by_bill.get(bill, 0)
        for bill in sorted(set(votes_by_bill) | set(executive_actions_with_votes_by_bill))
    }
    return {
        "files": len(files),
        "filesWithVotes": non_empty,
        "voteRecords": records,
        "votesByBill": votes_by_bill,
        "executiveActionFiles": len(executive_files),
        "executiveActionRecords": executive_action_records,
        "executiveActionsWithVotes": executive_actions_with_votes,
        "executiveActionLegislatorVotes": executive_action_legislator_votes,
        "executiveActionsByBill": executive_actions_by_bill,
        "executiveActionsWithVotesByBill": executive_actions_with_votes_by_bill,
        "sourceVoteRecordsByBill": source_votes_by_bill,
        "examples": examples,
    }


def vote_delta_inventory(
    legacy_votes: dict[str, Any],
    acquired_votes: dict[str, Any],
) -> dict[str, Any]:
    legacy_by_bill = legacy_votes["votesByBill"]
    acquired_by_bill = acquired_votes["votesByBill"]
    source_by_bill = acquired_votes["sourceVoteRecordsByBill"]
    bills = sorted(set(legacy_by_bill) | set(acquired_by_bill))
    source_bills = sorted(set(legacy_by_bill) | set(source_by_bill))
    deltas = [
        {
            "bill": bill,
            "legacyVoteActions": legacy_by_bill.get(bill, 0),
            "acquiredVoteRecords": acquired_by_bill.get(bill, 0),
            "delta": legacy_by_bill.get(bill, 0) - acquired_by_bill.get(bill, 0),
            "legacyVoteTypes": legacy_votes["voteTypesByBill"].get(bill, {}),
        }
        for bill in bills
    ]
    source_deltas = [
        {
            "bill": bill,
            "legacyVoteActions": legacy_by_bill.get(bill, 0),
            "sourceVoteRecords": source_by_bill.get(bill, 0),
            "delta": legacy_by_bill.get(bill, 0) - source_by_bill.get(bill, 0),
            "legacyVoteTypes": legacy_votes["voteTypesByBill"].get(bill, {}),
        }
        for bill in source_bills
    ]
    missing_acquired = [
        item
        for item in deltas
        if item["legacyVoteActions"] > 0 and item["acquiredVoteRecords"] == 0
    ]
    acquired_without_legacy = [
        item
        for item in deltas
        if item["legacyVoteActions"] == 0 and item["acquiredVoteRecords"] > 0
    ]
    missing_source = [
        item
        for item in source_deltas
        if item["legacyVoteActions"] > 0 and item["sourceVoteRecords"] == 0
    ]
    missing_acquired_vote_types: collections.Counter[str] = collections.Counter()
    for item in missing_acquired:
        missing_acquired_vote_types.update(item["legacyVoteTypes"])
    missing_source_vote_types: collections.Counter[str] = collections.Counter()
    for item in missing_source:
        missing_source_vote_types.update(item["legacyVoteTypes"])
    return {
        "billsWithLegacyVotesNoAcquiredVotes": len(missing_acquired),
        "billsWithAcquiredVotesNoLegacyVotes": len(acquired_without_legacy),
        "legacyVoteTypesForBillsWithNoAcquiredVotes": dict(missing_acquired_vote_types),
        "billsWithLegacyVotesNoSourceVoteRecords": len(missing_source),
        "legacyVoteTypesForBillsWithNoSourceVoteRecords": dict(missing_source_vote_types),
        "sourceVoteRecordsPerLegacyVoteAction": (
            sum(source_by_bill.values()) / sum(legacy_by_bill.values())
            if legacy_by_bill
            else 0
        ),
        "topLegacyOverAcquiredBills": sorted(
            [item for item in deltas if item["delta"] > 0],
            key=lambda item: (-item["delta"], item["bill"]),
        )[:25],
        "topAcquiredOverLegacyBills": sorted(
            [item for item in deltas if item["delta"] < 0],
            key=lambda item: (item["delta"], item["bill"]),
        )[:25],
        "legacyVotesNoAcquiredExamples": missing_acquired[:25],
        "acquiredVotesNoLegacyExamples": acquired_without_legacy[:25],
        "legacyVotesNoSourceExamples": missing_source[:25],
    }


def build_vote_inventory(state: Path, legacy: Path, session_id: int) -> dict[str, Any]:
    legacy_votes = legacy_vote_inventory(legacy)
    acquired_votes = acquired_vote_inventory(state, session_id)
    return {
        "schemaVersion": 1,
        "sessionId": session_id,
        "legacy": legacy_votes,
        "acquired": acquired_votes,
        "delta": vote_delta_inventory(legacy_votes, acquired_votes),
        "coverage": {
            "acquiredFilesPerLegacyActionFile": (
                acquired_votes["files"] / legacy_votes["actionFiles"]
                if legacy_votes["actionFiles"]
                else 0
            ),
            "acquiredVoteRecordsPerLegacyVoteAction": (
                acquired_votes["voteRecords"] / legacy_votes["voteActions"]
                if legacy_votes["voteActions"]
                else 0
            ),
            "sourceVoteRecordsPerLegacyVoteAction": (
                sum(acquired_votes["sourceVoteRecordsByBill"].values())
                / legacy_votes["voteActions"]
                if legacy_votes["voteActions"]
                else 0
            ),
        },
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Report current vote coverage in legacy and acquired local data"
    )
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    config = load_session_config(arguments.session_config)
    report = build_vote_inventory(arguments.state, arguments.legacy, config.session_id)
    write_report(arguments.output, report)
    print(
        "Vote coverage: "
        f"{report['legacy']['voteActions']} legacy vote-attached actions; "
        f"{report['acquired']['voteRecords']} acquired vote records "
        f"and {report['acquired']['executiveActionsWithVotes']} executive actions with votes "
        f"across {report['acquired']['files']} bill files; "
        f"{report['delta']['billsWithLegacyVotesNoSourceVoteRecords']} bills have "
        "legacy vote actions but no local source vote records"
    )
    print(f"Vote coverage report: {arguments.output}")


if __name__ == "__main__":
    main()
