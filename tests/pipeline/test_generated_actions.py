from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_actions import build_generated_actions


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class GeneratedActionsTest(unittest.TestCase):
    def test_writes_source_derived_actions_with_votes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "actions"
            write_json(legacy / "committees.json", [])
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "HOUSE", "number": 1},
                    }
                },
            )
            write_json(
                state / "sessions/2/bills/records/HB-2.json",
                {
                    "billNumber": 2,
                    "billType": {"code": "HB"},
                    "draft": {
                        "billStatuses": [
                            {
                                "id": 10,
                                "timeStamp": "2027-01-01T09:00:00",
                                "billStatusCode": {"name": "(H) 2nd Reading Passed", "chamber": "HOUSE"},
                            }
                        ]
                    },
                },
            )
            write_json(
                state / "sessions/2/votes/HB-2.json",
                [
                    {
                        "motion": "Do Pass",
                        "sessionId": 2,
                        "systemId": {"chamber": "HOUSE", "sequence": 1},
                        "billStatus": {"id": 10},
                        "legislatorVotes": [{"legislatorId": 1, "voteType": "YES"}],
                    }
                ],
            )

            summary = build_generated_actions(state=state, legacy=legacy, session_id=2, output=output)

            self.assertEqual(summary["bills"], 1)
            self.assertEqual(summary["actions"], 1)
            self.assertEqual(summary["actionsWithVotes"], 1)
            actions = json.loads((output / "HB-2-actions.json").read_text(encoding="utf-8"))
            self.assertEqual(actions[0]["vote"]["action"], "HB2-0001")
            self.assertEqual(actions[0]["vote"]["motion"], "2nd Reading Passed")
            self.assertEqual(actions[0]["vote"]["votes"][0]["name"], "Jane Doe")
            self.assertTrue(actions[0]["firstChamberFloorAction"])
            self.assertTrue(actions[0]["preliminaryPassage"])

    def test_preserves_unvoted_duplicate_committee_executive_action_with_voted_twin(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "actions"
            write_json(legacy / "committees.json", [{"id": 1, "name": "House Test"}])
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "HOUSE", "number": 1},
                    }
                },
            )
            write_json(
                state / "sessions/2/bills/records/HB-2.json",
                {
                    "billNumber": 2,
                    "billType": {"code": "HB"},
                    "draft": {
                        "billStatuses": [
                            {
                                "id": 10,
                                "timeStamp": "2027-01-01T09:00:00",
                                "standingCommitteeId": 1,
                                "billStatusCode": {
                                    "name": "(H) Committee Executive Action--Bill Passed",
                                    "chamber": "HOUSE",
                                },
                            },
                            {
                                "id": 11,
                                "timeStamp": "2027-01-01T09:00:00",
                                "standingCommitteeId": 1,
                                "billStatusCode": {
                                    "name": "(H) Committee Executive Action--Bill Passed",
                                    "chamber": "HOUSE",
                                },
                            },
                        ]
                    },
                },
            )
            write_json(
                state / "sessions/2/executive-actions/HB-2.json",
                [
                    {
                        "billStatusId": 11,
                        "legislatorVotes": [
                            {"membership": {"legislatorId": 1}, "committeeVote": "YES"}
                        ],
                    }
                ],
            )

            summary = build_generated_actions(state=state, legacy=legacy, session_id=2, output=output)

            self.assertEqual(summary["bills"], 1)
            self.assertEqual(summary["actions"], 2)
            self.assertEqual(summary["actionsWithVotes"], 1)
            actions = json.loads((output / "HB-2-actions.json").read_text(encoding="utf-8"))
            self.assertEqual([action["id"] for action in actions], ["HB2-0001", "HB2-0002"])
            self.assertIsNone(actions[0]["vote"])
            self.assertEqual(actions[1]["vote"]["type"], "committee")

    def test_preserves_multiple_voted_committee_actions_with_same_label(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "actions"
            write_json(legacy / "committees.json", [{"id": 1, "name": "House Test"}])
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "HOUSE", "number": 1},
                    }
                },
            )
            write_json(
                state / "sessions/2/bills/records/HB-2.json",
                {
                    "billNumber": 2,
                    "billType": {"code": "HB"},
                    "draft": {
                        "billStatuses": [
                            {
                                "id": 10,
                                "timeStamp": "2027-01-01T09:00:00",
                                "standingCommitteeId": 1,
                                "billStatusCode": {
                                    "name": "(H) Committee Executive Action--Bill Passed",
                                    "chamber": "HOUSE",
                                },
                            },
                            {
                                "id": 11,
                                "timeStamp": "2027-01-01T09:00:00",
                                "standingCommitteeId": 1,
                                "billStatusCode": {
                                    "name": "(H) Committee Executive Action--Bill Passed",
                                    "chamber": "HOUSE",
                                },
                            },
                        ]
                    },
                },
            )
            write_json(
                state / "sessions/2/executive-actions/HB-2.json",
                [
                    {
                        "billStatusId": 10,
                        "legislatorVotes": [
                            {"membership": {"legislatorId": 1}, "committeeVote": "YES"}
                        ],
                    },
                    {
                        "billStatusId": 11,
                        "legislatorVotes": [
                            {"membership": {"legislatorId": 1}, "committeeVote": "NO"}
                        ],
                    },
                ],
            )

            summary = build_generated_actions(state=state, legacy=legacy, session_id=2, output=output)

            self.assertEqual(summary["bills"], 1)
            self.assertEqual(summary["actions"], 2)
            self.assertEqual(summary["actionsWithVotes"], 2)
            actions = json.loads((output / "HB-2-actions.json").read_text(encoding="utf-8"))
            self.assertEqual([action["id"] for action in actions], ["HB2-0001", "HB2-0002"])
            self.assertEqual([action["vote"]["count"] for action in actions], [{"Y": 1, "N": 0}, {"Y": 0, "N": 1}])


if __name__ == "__main__":
    unittest.main()
