from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_bills import build_generated_bills


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class GeneratedBillsTest(unittest.TestCase):
    def test_builds_source_derived_bill_preview_and_parity_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            write_json(
                state / "legislators/lookup.json",
                {
                    "1": {
                        "id": 1,
                        "firstName": "Jane",
                        "lastName": "Doe",
                        "name": "Jane Doe",
                        "party": "D",
                        "district": {"chamber": "HOUSE", "number": 12},
                    }
                },
            )
            write_json(
                state / "sessions/2/bills/records/HB-20.json",
                {
                    "billNumber": 20,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "sponsorId": 1,
                    "draft": {
                        "draftNumber": "LC0020",
                        "shortTitle": "Test bill",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Taxation",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            write_json(
                legacy / "bills.json",
                [
                    {
                        "key": "hb-20",
                        "identifier": "HB 20",
                        "identifierLong": "House Bill 20",
                        "chamber": "house",
                        "title": "Test bill",
                        "session": "2",
                        "lcIdentifier": "LC0020",
                        "type": "house bill",
                        "status": None,
                        "progress": [
                            {
                                "step": "introduced",
                                "status": "future",
                                "statusLabel": "Not introduced",
                                "statusDate": None,
                            },
                            {
                                "step": "first committee",
                                "status": "future",
                                "statusLabel": None,
                                "statusDate": None,
                            },
                            {
                                "step": "first chamber",
                                "status": "future",
                                "statusLabel": None,
                                "statusDate": None,
                            },
                            {
                                "step": "second chamber",
                                "status": "future",
                                "statusLabel": None,
                                "statusDate": None,
                            },
                            {
                                "step": "reconciliation",
                                "status": "skipped",
                                "statusLabel": None,
                                "statusDate": None,
                            },
                            {
                                "step": "governor",
                                "status": "future",
                                "statusLabel": None,
                                "statusDate": None,
                            },
                        ],
                        "hasBeenSentToGovernor": False,
                        "sponsor": {
                            "name": "Jane Doe",
                            "party": "D",
                            "locale": None,
                            "district": "HD 12",
                        },
                        "subjects": ["Taxation (Generally)"],
                        "voteRequirements": ["SIMPLE"],
                        "voteMajorityRequired": "Simple",
                        "lawsUrl": "https://bills.legmt.gov/#/laws/bill/2/LC0020?open_tab=sum",
                    }
                ],
            )

            summary = build_generated_bills(
                state=state,
                legacy=legacy,
                session_id=2,
                output=output,
                report=report,
                actions=actions,
            )

            self.assertEqual(summary["counts"]["generatedBills"], 1)
            self.assertTrue((output / "bills.json").exists())
            self.assertTrue(report.exists())
            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(bills[0]["identifier"], "HB 20")
            self.assertEqual(bills[0]["sponsor"]["district"], "HD 12")
            self.assertEqual(bills[0]["subjects"], ["Taxation (Generally)"])
            self.assertEqual(
                set(summary["fieldMismatches"].values()),
                {0},
            )

    def test_applies_legacy_budget_bill_and_vote_threshold_labels(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            write_json(state / "legislators/lookup.json", {})
            write_json(
                state / "sessions/2/bills/records/HB-15.json",
                {
                    "billNumber": 15,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "draft": {
                        "draftNumber": "LC0015",
                        "shortTitle": "Budget test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "TWO_THIRDS",
                                }
                            },
                            {
                                "subjectCode": {
                                    "description": "Water",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            write_json(legacy / "bills.json", [{"identifier": "HB 15"}])

            build_generated_bills(
                state=state,
                legacy=legacy,
                session_id=2,
                output=output,
                report=report,
                actions=actions,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(bills[0]["type"], "budget bill")
            self.assertEqual(bills[0]["voteRequirements"], ["TWO_THIRDS", "SIMPLE"])
            self.assertEqual(bills[0]["voteMajorityRequired"], "2/3 of Each House")

    def test_applies_procedural_type_before_state_bill_type(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            write_json(state / "legislators/lookup.json", {})
            write_json(
                state / "sessions/2/bills/records/HB-316.json",
                {
                    "billNumber": 316,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "draft": {
                        "draftNumber": "LC0316",
                        "shortTitle": "Constitutional test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Constitutional Amendment Proposals",
                                    "voteMajorityType": "TWO_THIRDS_LEGISLATURE",
                                }
                            }
                        ],
                    },
                },
            )
            write_json(legacy / "bills.json", [{"identifier": "HB 316"}])

            build_generated_bills(
                state=state,
                legacy=legacy,
                session_id=2,
                output=output,
                report=report,
                actions=actions,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(bills[0]["type"], "constitutional amendment")
            self.assertEqual(bills[0]["voteMajorityRequired"], "2/3 of Entire Legislature")

    def test_builds_status_and_governor_transmission_from_latest_state_status(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            write_json(state / "legislators/lookup.json", {})
            write_json(
                state / "sessions/2/bills/records/HB-2.json",
                {
                    "billNumber": 2,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "draft": {
                        "draftNumber": "LC0002",
                        "shortTitle": "Status test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                        "billStatuses": [
                            {
                                "billStatusCode": {
                                    "name": "(H) Transmitted to Governor",
                                    "billProgressCategory": {
                                        "description": "Transmitted to Governor"
                                    },
                                }
                            },
                            {
                                "billStatusCode": {
                                    "name": "Chapter Number Assigned",
                                    "billProgressCategory": {"description": "Became Law"},
                                }
                            },
                        ],
                    },
                },
            )
            write_json(
                legacy / "bills.json",
                [
                    {
                        "identifier": "HB 2",
                        "status": {
                            "key": "Became Law",
                            "label": "",
                            "step": "Passed",
                            "status": "became-law",
                            "statusAtSessionEnd": "became law",
                        },
                        "hasBeenSentToGovernor": True,
                    }
                ],
            )

            summary = build_generated_bills(
                state=state,
                legacy=legacy,
                session_id=2,
                output=output,
                report=report,
                actions=actions,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(bills[0]["status"]["key"], "Became Law")
            self.assertTrue(bills[0]["hasBeenSentToGovernor"])
            self.assertEqual(summary["fieldMismatches"]["status"], 0)
            self.assertEqual(summary["fieldMismatches"]["hasBeenSentToGovernor"], 0)


if __name__ == "__main__":
    unittest.main()
