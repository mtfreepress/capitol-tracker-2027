from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_bills import build_generated_bills, clean_bill_article_tag


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def isolated_inputs(root: Path) -> dict[str, Path]:
    return {
        "annotations_path": root / "annotations",
        "articles_path": root / "articles.json",
        "documents": root / "documents",
        "calendar": root / "calendar.json",
    }


class GeneratedBillsTest(unittest.TestCase):
    def test_clean_bill_article_tag_preserves_compound_legacy_wording(self) -> None:
        self.assertEqual(
            clean_bill_article_tag("House Bill 15. House Bill 266"),
            "HB 15. House Bill 266",
        )
        self.assertEqual(
            clean_bill_article_tag("HB 492 House Bill 252"),
            "HB 492 HB 252",
        )
        self.assertEqual(
            clean_bill_article_tag("House Joint Resolution 1"),
            "HJ R 1",
        )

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
                        "requestor": "Jane Doe",
                        "subjects": ["Taxation (Generally)"],
                        "tags": [],
                        "isMajorBill": None,
                        "majorBillCategory": None,
                        "explanation": None,
                        "billPageText": None,
                        "articles": [],
                        "numArticles": 0,
                        "vetoMemoUrl": None,
                        "vetoPollUrl": None,
                        "vetoProgress": [],
                        "voteRequirements": ["SIMPLE"],
                        "voteMajorityRequired": "Simple",
                        "lawsUrl": "https://bills.legmt.gov/#/laws/bill/2/LC0020?open_tab=sum",
                        "deadlineCategory": "undefined",
                        "transmittalDeadline": "undefined",
                        "secondHouseReturnIfAmendedDeadline": "undefined",
                        "textUrl": None,
                        "fiscalNoteUrl": None,
                        "amendmentsUrl": None,
                        "legalNoteUrl": None,
                        "isOnCalendar": False,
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
                **isolated_inputs(root),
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
                **isolated_inputs(root),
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
                **isolated_inputs(root),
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
                **isolated_inputs(root),
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(bills[0]["status"]["key"], "Became Law")
            self.assertTrue(bills[0]["hasBeenSentToGovernor"])
            self.assertEqual(summary["fieldMismatches"]["status"], 0)
            self.assertEqual(summary["fieldMismatches"]["hasBeenSentToGovernor"], 0)

    def test_builds_manual_bill_annotations_and_article_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            annotations = root / "annotations"
            articles = root / "articles.json"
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
                        "shortTitle": "Budget test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            annotations.mkdir(parents=True)
            (annotations / "hb-2.yml").write_text(
                "\n".join(
                    [
                        "---",
                        "identifier: HB 2",
                        "billPageText: |",
                        "  Budget bill text.",
                        "isKeyBill: true",
                        "category: Major budget bills",
                        "Explanation: Main state budget bill",
                        "vetoMemoUrl: /veto-letters/HB-2/test.pdf",
                    ]
                ),
                encoding="utf-8",
            )
            write_json(
                articles,
                [
                    {
                        "title": "Budget story",
                        "date": "2025-01-01T00:00:00",
                        "link": "https://example.com/story",
                        "tags": ["2025 legislature", "House Bill 2"],
                        "categories": ["Budget"],
                        "featuredImage": "https://example.com/image",
                        "author": "Reporter",
                    }
                ],
            )
            write_json(
                legacy / "bills.json",
                [
                    {
                        "identifier": "HB 2",
                        "tags": [],
                        "isMajorBill": True,
                        "majorBillCategory": "Major budget bills",
                        "explanation": "Main state budget bill",
                        "billPageText": "Budget bill text.\n",
                        "articles": [
                            {
                                "title": "Budget story",
                                "category": "Budget",
                                "subtitle": "",
                                "date": "2025-01-01T07:00:00.000Z",
                                "link": "https://example.com/story",
                                "author": "Reporter",
                                "imageUrl": "https://example.com/image",
                                "billTags": ["HB 2"],
                                "lawmakerTags": [],
                                "governorTags": [],
                            }
                        ],
                        "numArticles": 1,
                        "vetoMemoUrl": "/veto-letters/HB-2/test.pdf",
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
                annotations_path=annotations,
                articles_path=articles,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertTrue(bills[0]["isMajorBill"])
            self.assertEqual(bills[0]["majorBillCategory"], "Major budget bills")
            self.assertEqual(bills[0]["billPageText"], "Budget bill text.\n")
            self.assertEqual(bills[0]["articles"][0]["billTags"], ["HB 2"])
            self.assertEqual(summary["fieldMismatches"]["articles"], 0)
            self.assertEqual(summary["fieldMismatches"]["billPageText"], 0)

    def test_builds_veto_memo_url_from_document_archive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            documents = root / "documents"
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
                        "shortTitle": "Budget test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            veto_dir = documents / "veto-letters" / "HB-2"
            veto_dir.mkdir(parents=True)
            (veto_dir / "HB0002GovVeto(1).pdf").write_text("", encoding="utf-8")
            (veto_dir / "HB-2-Veto-Poll.pdf").write_text("", encoding="utf-8")
            write_json(
                legacy / "bills.json",
                [
                    {
                        "identifier": "HB 2",
                        "vetoMemoUrl": "/veto-letters/HB-2/HB0002GovVeto%281%29.pdf",
                        "vetoPollUrl": "/veto-letters/HB-2/HB-2-Veto-Poll.pdf",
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
                annotations_path=root / "annotations",
                articles_path=root / "articles.json",
                documents=documents,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(
                bills[0]["vetoMemoUrl"],
                "/veto-letters/HB-2/HB0002GovVeto%281%29.pdf",
            )
            self.assertEqual(
                bills[0]["vetoPollUrl"],
                "/veto-letters/HB-2/HB-2-Veto-Poll.pdf",
            )
            self.assertEqual(summary["fieldMismatches"]["vetoMemoUrl"], 0)

    def test_builds_veto_poll_url_without_treating_it_as_veto_memo(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            documents = root / "documents"
            write_json(state / "legislators/lookup.json", {})
            write_json(
                state / "sessions/2/bills/records/HB-610.json",
                {
                    "billNumber": 610,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "draft": {
                        "draftNumber": "LC0610",
                        "shortTitle": "Veto poll test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            veto_dir = documents / "veto-letters" / "HB-610"
            veto_dir.mkdir(parents=True)
            (veto_dir / "HB-610-Veto-Poll.pdf").write_text("", encoding="utf-8")
            write_json(
                legacy / "bills.json",
                [
                    {
                        "identifier": "HB 610",
                        "vetoMemoUrl": None,
                        "vetoPollUrl": "/veto-letters/HB-610/HB-610-Veto-Poll.pdf",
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
                annotations_path=root / "annotations",
                articles_path=root / "articles.json",
                documents=documents,
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertIsNone(bills[0]["vetoMemoUrl"])
            self.assertEqual(
                bills[0]["vetoPollUrl"],
                "/veto-letters/HB-610/HB-610-Veto-Poll.pdf",
            )
            self.assertEqual(summary["fieldMismatches"]["vetoMemoUrl"], 0)

    def test_builds_veto_progress_from_veto_override_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            output = root / "generated/bills"
            actions = root / "generated/actions"
            report = root / "bill-parity.json"
            write_json(state / "legislators/lookup.json", {})
            write_json(
                state / "sessions/2/bills/records/HB-182.json",
                {
                    "billNumber": 182,
                    "billType": {
                        "chamber": "HOUSE",
                        "code": "HB",
                        "description": "House Bill",
                    },
                    "draft": {
                        "draftNumber": "LC0182",
                        "shortTitle": "Veto test",
                        "subjects": [
                            {
                                "subjectCode": {
                                    "description": "Appropriations",
                                    "voteMajorityType": "SIMPLE",
                                }
                            }
                        ],
                    },
                },
            )
            write_json(
                actions / "HB-182-actions.json",
                [
                    {
                        "date": "05/13/2025",
                        "description": "Vetoed by Governor",
                        "vetoed": True,
                    },
                    {
                        "date": "05/27/2025",
                        "description": "Veto Override Vote Mail Poll in Progress",
                        "vetoOverridePending": True,
                    },
                    {
                        "date": "06/27/2025",
                        "description": "Veto Override Failed in Legislature",
                        "vetoOverrideFailed": True,
                    },
                ],
            )
            write_json(
                legacy / "bills.json",
                [
                    {
                        "identifier": "HB 182",
                        "vetoProgress": [
                            {
                                "step": "governor veto",
                                "status": "blocked",
                                "statusLabel": "Governor veto",
                                "statusDate": "05/13/2025",
                            },
                            {
                                "step": "veto override poll",
                                "status": "passed",
                                "statusLabel": "Override poll sent",
                                "statusDate": "05/27/2025",
                            },
                            {
                                "step": "veto override outcome",
                                "status": "blocked",
                                "statusLabel": "Override failed",
                                "statusDate": "06/27/2025",
                            },
                        ],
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
                **isolated_inputs(root),
            )

            bills = json.loads((output / "bills.json").read_text(encoding="utf-8"))
            self.assertEqual(
                [step["step"] for step in bills[0]["vetoProgress"]],
                ["governor veto", "veto override poll", "veto override outcome"],
            )
            self.assertEqual(summary["fieldMismatches"]["vetoProgress"], 0)


if __name__ == "__main__":
    unittest.main()
