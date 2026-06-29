from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.vote_inventory import build_vote_inventory


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class VoteInventoryTest(unittest.TestCase):
    def test_reports_legacy_and_acquired_vote_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            state = root / "state"
            write_json(
                legacy / "bills/HB-2-actions.json",
                [
                    {
                        "description": "2nd Reading Passed",
                        "vote": {"type": "floor"},
                    },
                    {"description": "Introduced", "vote": None},
                ],
            )
            write_json(
                state / "sessions/2/votes/HB-2.json",
                [{"id": 1}, {"id": 2}],
            )

            report = build_vote_inventory(state, legacy, 2)

            self.assertEqual(report["legacy"]["voteActions"], 1)
            self.assertEqual(report["legacy"]["billsWithVotes"], 1)
            self.assertEqual(report["legacy"]["voteTypes"], {"floor": 1})
            self.assertEqual(report["legacy"]["votesByBill"], {"HB 2": 1})
            self.assertEqual(report["acquired"]["files"], 1)
            self.assertEqual(report["acquired"]["voteRecords"], 2)
            self.assertEqual(report["acquired"]["votesByBill"], {"HB 2": 2})
            self.assertEqual(report["acquired"]["sourceVoteRecordsByBill"], {"HB 2": 2})
            self.assertEqual(report["delta"]["billsWithLegacyVotesNoAcquiredVotes"], 0)
            self.assertEqual(report["delta"]["billsWithLegacyVotesNoSourceVoteRecords"], 0)
            self.assertEqual(report["delta"]["topAcquiredOverLegacyBills"][0]["bill"], "HB 2")

    def test_reports_bills_with_legacy_votes_but_no_acquired_votes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            state = root / "state"
            write_json(
                legacy / "bills/HB-2-actions.json",
                [{"description": "2nd Reading Passed", "vote": {"type": "floor"}}],
            )
            write_json(state / "sessions/2/votes/HB-2.json", [])

            report = build_vote_inventory(state, legacy, 2)

            self.assertEqual(report["delta"]["billsWithLegacyVotesNoAcquiredVotes"], 1)
            self.assertEqual(
                report["delta"]["legacyVotesNoAcquiredExamples"][0]["bill"],
                "HB 2",
            )
            self.assertEqual(report["delta"]["billsWithLegacyVotesNoSourceVoteRecords"], 1)

    def test_executive_actions_count_as_local_vote_source_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            state = root / "state"
            write_json(
                legacy / "bills/HB-2-actions.json",
                [{"description": "Committee Executive Action--Bill Passed", "vote": {"type": "committee"}}],
            )
            write_json(state / "sessions/2/votes/HB-2.json", [])
            write_json(
                state / "sessions/2/executive-actions/HB-2.json",
                [
                    {
                        "id": 1,
                        "billStatusId": 10,
                        "legislatorVotes": [{"legislatorId": 1, "committeeVote": "YES"}],
                    }
                ],
            )

            report = build_vote_inventory(state, legacy, 2)

            self.assertEqual(report["acquired"]["executiveActionRecords"], 1)
            self.assertEqual(report["acquired"]["executiveActionsWithVotes"], 1)
            self.assertEqual(report["acquired"]["sourceVoteRecordsByBill"], {"HB 2": 1})
            self.assertEqual(report["delta"]["billsWithLegacyVotesNoAcquiredVotes"], 1)
            self.assertEqual(report["delta"]["billsWithLegacyVotesNoSourceVoteRecords"], 0)


if __name__ == "__main__":
    unittest.main()
