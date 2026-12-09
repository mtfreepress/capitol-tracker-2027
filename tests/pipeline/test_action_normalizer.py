from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.action_normalizer import (
    ACTION_FLAGS_BY_DESCRIPTION,
    bill_holder,
    clean_status_name,
    compare_actions,
    load_committee_names,
    normalize_actions_for_bill,
)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class ActionNormalizerTest(unittest.TestCase):
    def test_cleans_status_prefixes(self) -> None:
        self.assertEqual(clean_status_name("(H) Introduced"), ("H", "Introduced"))
        self.assertEqual(
            clean_status_name("Chapter Number Assigned"),
            (None, "Chapter Number Assigned"),
        )

    def test_maps_bill_holders(self) -> None:
        self.assertEqual(bill_holder("LC", "Drafter Assigned"), "drafter")
        self.assertEqual(bill_holder("LC", "Draft Delivered to Requester"), "sponsor")
        self.assertEqual(bill_holder("H", "Introduced"), "house")
        self.assertEqual(bill_holder("S", "Introduced"), "senate")
        self.assertEqual(bill_holder("H", "Transmitted to Governor"), "governor")
        self.assertEqual(bill_holder("S", "Signed by Governor"), "governor")
        self.assertEqual(bill_holder(None, "Chapter Number Assigned"), "sos")
        self.assertEqual(bill_holder("S", "Returned to House"), "house")
        self.assertEqual(bill_holder("H", "Returned to Senate"), "senate")
        self.assertEqual(
            bill_holder("H", "Returned with Governor's Proposed Amendments"),
            "governor",
        )
        self.assertEqual(
            bill_holder("S", "Veto Override Failed in Legislature"),
            "governor",
        )

    def test_loads_committee_aliases_and_input_titles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            inputs = root / "inputs.json"
            write_json(legacy / "committees.json", [{"id": 4, "name": "House Appropriations"}])
            write_json(inputs, [{"committee_id": "27", "title": "(S) Finance and Claims"}])

            names = load_committee_names(legacy, inputs)

            self.assertEqual(names[4], "House Appropriations")
            self.assertEqual(names[27], "Senate Finance and Claims")
            self.assertEqual(
                names[38],
                "Joint Appropriations Section F — Long-Range Planning",
            )

    def test_normalizes_state_statuses_to_legacy_action_shape(self) -> None:
        record = {
            "billNumber": 2,
            "billType": {"code": "HB"},
            "draft": {
                "billStatuses": [
                    {
                        "id": 2,
                        "timeStamp": "2027-01-02T09:00:00",
                        "billStatusCode": {"name": "(H) Introduced"},
                    },
                    {
                        "id": 1,
                        "timeStamp": "2027-01-01T09:00:00",
                        "billStatusCode": {"name": "(LC) Drafter Assigned"},
                    },
                ]
            },
        }

        actions = normalize_actions_for_bill(record, committee_names={})

        self.assertEqual(actions[0]["id"], "HB2-0001")
        self.assertEqual(actions[0]["bill"], "HB 2")
        self.assertEqual(actions[0]["date"], "01/01/2027")
        self.assertEqual(actions[0]["description"], "Drafter Assigned")
        self.assertEqual(actions[0]["billHolder"], "drafter")
        self.assertTrue(actions[0]["inDrafting"])
        self.assertEqual(actions[1]["description"], "Introduced")
        self.assertEqual(actions[1]["billHolder"], "house")

    def test_duplicate_procedure_keys_keep_rich_workflow_flags(self) -> None:
        flags = ACTION_FLAGS_BY_DESCRIPTION["Committee Report--Bill Passed"]

        self.assertTrue(flags["committeeAction"])
        self.assertTrue(flags["advanced"])

    def test_compares_generated_actions_to_legacy_actions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            write_json(
                state / "sessions/2/bills/records/HB-2.json",
                {
                    "billNumber": 2,
                    "billType": {"code": "HB"},
                    "draft": {
                        "billStatuses": [
                            {
                                "id": 1,
                                "timeStamp": "2027-01-01T09:00:00",
                                "billStatusCode": {"name": "(LC) Drafter Assigned"},
                            }
                        ]
                    },
                },
            )
            write_json(legacy / "committees.json", [])
            write_json(
                legacy / "bills/HB-2-actions.json",
                [
                    {
                        "id": "HB2-0001",
                        "bill": "HB 2",
                        "date": "01/01/2027",
                        "committeeHearingTime": None,
                        "description": "Drafter Assigned",
                        "billHolder": "drafter",
                        "committee": None,
                        "recordings": [],
                        "transcriptUrl": None,
                        "key": "Drafter Assigned",
                        "inDrafting": True,
                        "vote": None,
                    }
                ],
            )

            report = compare_actions(state=state, legacy=legacy, session_id=2)

            self.assertEqual(report["counts"]["billsCompared"], 1)
            self.assertEqual(report["counts"]["signatureMatches"], 1)
            self.assertEqual(report["counts"]["exactBillMatches"], 1)

    def test_vote_source_parity_uses_executive_actions_and_skips_indefinite_postpone(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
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
                                "billStatusCode": {"name": "(H) Committee Executive Action--Bill Passed"},
                            },
                            {
                                "id": 11,
                                "timeStamp": "2027-01-02T09:00:00",
                                "billStatusCode": {"name": "(H) 2nd Reading Passed"},
                            },
                            {
                                "id": 12,
                                "timeStamp": "2027-01-03T09:00:00",
                                "billStatusCode": {"name": "(H) 2nd Reading Indefinitely Postponed"},
                            },
                        ]
                    },
                },
            )
            write_json(legacy / "committees.json", [])
            write_json(
                legacy / "bills/HB-2-actions.json",
                [
                    {"vote": {"type": "committee"}},
                    {"vote": {"type": "floor"}},
                ],
            )
            write_json(
                state / "sessions/2/executive-actions/HB-2.json",
                [{"billStatusId": 10, "legislatorVotes": [{"committeeVote": "YES"}]}],
            )
            write_json(
                state / "sessions/2/votes/HB-2.json",
                [
                    {"motion": "Do Pass", "billStatus": {"id": 11}},
                    {"motion": "Indefinitely Postpone", "billStatus": {"id": 12}},
                ],
            )

            report = compare_actions(state=state, legacy=legacy, session_id=2)

            self.assertEqual(report["voteSources"]["billsWithLegacyVotes"], 1)
            self.assertEqual(report["voteSources"]["sourceStatusIdMatches"], 1)
            self.assertEqual(report["voteSources"]["sourceDifferences"], [{"difference": 0, "bills": 1}])


if __name__ == "__main__":
    unittest.main()
