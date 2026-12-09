from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.release import build_release, promote_release
from packages.data.validate import validate_release
from scripts.pipeline.deploy import build_deploy_manifest, diff_manifests


class ReleaseBuilderTest(unittest.TestCase):
    def test_fresh_output_directories_produce_identical_manifest_and_pointer_bytes(self):
        first = self.build_release()
        manifest = (self.output / "releases" / first["releaseId"] / "manifest.json").read_bytes()
        pointer = (self.output / "current.json").read_bytes()
        self.output = self.root / "fresh-artifacts"
        second = self.build_release()
        self.assertEqual(second["releaseId"], first["releaseId"])
        self.assertEqual((self.output / "releases" / second["releaseId"] / "manifest.json").read_bytes(), manifest)
        self.assertEqual((self.output / "current.json").read_bytes(), pointer)

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.public = self.root / "public"
        self.output = self.root / "artifacts"
        self.generated_actions = self.root / "generated-actions"
        self.generated_bills = self.root / "generated-bills.json"
        self.generated_articles = self.root / "generated-articles.json"
        self.generated_governor = self.root / "generated-governor.json"
        self.generated_pages = self.root / "generated-pages"
        self.generated_committees = self.root / "generated-committees.json"
        self.generated_lawmakers = self.root / "generated-lawmakers.json"
        self.generated_calendar = self.root / "generated-calendar.json"
        (self.source / "bills").mkdir(parents=True)
        self.public.mkdir()

        self.write("bills.json", [{
            "key": "hb-1",
            "identifier": "HB 1",
            "title": "Test bill",
            "type": "house bill",
            "status": {"key": "Drafting"},
        }])
        self.write("lawmakers.json", [{
            "key": "Test-Lawmaker",
            "name": "Test Lawmaker",
            "party": "I",
            "chamber": "house",
        }])
        self.write("committees.json", [{
            "key": "test-committee",
            "name": "Test Committee",
            "chamber": "house",
            "bills": ["HB 1"],
        }])
        self.write("calendar.json", {
            "dateKeys": ["01-01-2027"],
            "dateMap": {"01-01-2027": {"billsInvolved": ["HB 1"]}},
        })
        self.write_generated_page("header.json", {"updateTime": "2027-01-01T00:00:00Z"})
        self.write("bills/HB-1-actions.json", [{"description": "Introduced"}])
        self.write_generated_action("HB-1-actions.json", [{"description": "Generated introduced"}])
        self.write_generated_bills(
            [
                {
                    "key": "hb-1",
                    "identifier": "HB 1",
                    "identifierLong": "House Bill 1",
                    "chamber": "house",
                    "title": "Generated bill",
                    "session": "2",
                    "lcIdentifier": "LC0001",
                    "type": "house bill",
                    "status": {"key": "Drafting"},
                    "hasBeenSentToGovernor": False,
                    "sponsor": {},
                    "requestor": None,
                    "subjects": [],
                    "tags": [],
                    "isMajorBill": False,
                    "majorBillCategory": None,
                    "explanation": None,
                    "billPageText": "",
                    "articles": [],
                    "numArticles": 0,
                    "progress": [],
                    "vetoMemoUrl": None,
                    "vetoPollUrl": None,
                    "vetoProgress": [],
                    "voteRequirements": [],
                    "voteMajorityRequired": None,
                    "lawsUrl": "https://example.com/hb-1",
                    "deadlineCategory": "undefined",
                    "transmittalDeadline": "undefined",
                    "secondHouseReturnIfAmendedDeadline": "undefined",
                    "textUrl": "/bill-texts/HB-1/HB-1.pdf",
                    "fiscalNoteUrl": None,
                    "amendmentsUrl": None,
                    "legalNoteUrl": None,
                    "isOnCalendar": False,
                }
            ]
        )
        self.write_generated_articles([])
        self.write_generated_governor({"text": "Generated governor", "articles": []})
        self.write_generated_page("bill-categories.json", [])
        self.write_generated_page("contact.json", {"text": "Generated contact"})
        self.write_generated_page("participation.json", {"text": "Generated participation"})
        self.write_generated_page("process-annotations.json", [])
        self.write_generated_page("house.json", {"text": "Generated house", "leadership": []})
        self.write_generated_page("senate.json", {"text": "Generated senate", "leadership": []})
        self.write_generated_committees([
            {
                "key": "test-committee",
                "name": "Generated Committee",
                "chamber": "house",
                "bills": ["HB 1"],
                "members": [],
            }
        ])
        self.write_generated_lawmakers([
            {
                "key": "Test-Lawmaker",
                "name": "Generated Lawmaker",
                "party": "I",
                "chamber": "house",
                "isActive": True,
            }
        ])
        self.write_generated_calendar(
            {
                "dateKeys": ["01-01-2027"],
                "dateMap": {
                    "01-01-2027": {
                        "key": "01-01-2027",
                        "date": "01/01/2027",
                        "billsInvolved": ["HB 1"],
                        "hearings": [],
                        "floorDebates": [],
                        "finalVotes": [],
                    }
                },
                "dates": [
                    {
                        "key": "01-01-2027",
                        "date": "01/01/2027",
                        "billsInvolved": ["HB 1"],
                        "hearings": [],
                        "floorDebates": [],
                        "finalVotes": [],
                    }
                ],
            }
        )

    def build_release(self, **kwargs):
        defaults = {
            "generated_actions": self.generated_actions,
            "generated_bills": self.generated_bills,
            "generated_articles": self.generated_articles,
            "generated_governor": self.generated_governor,
            "generated_pages": self.generated_pages,
            "generated_committees": self.generated_committees,
            "generated_lawmakers": self.generated_lawmakers,
            "generated_calendar": self.generated_calendar,
        }
        defaults.update(kwargs)
        return build_release(self.public, self.output, **defaults)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write(self, relative: str, value: object) -> None:
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_public_json(self, relative: str, value: object) -> None:
        path = self.public / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_action(self, relative: str, value: object) -> None:
        if isinstance(value, list):
            value = [
                {"id": f"HB1-{index:04d}", "bill": "HB 1", **action}
                if isinstance(action, dict) else action
                for index, action in enumerate(value, 1)
            ]
        path = self.generated_actions / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_bills(self, value: object) -> None:
        self.generated_bills.parent.mkdir(parents=True, exist_ok=True)
        self.generated_bills.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_articles(self, value: object) -> None:
        self.generated_articles.parent.mkdir(parents=True, exist_ok=True)
        self.generated_articles.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_governor(self, value: object) -> None:
        self.generated_governor.parent.mkdir(parents=True, exist_ok=True)
        self.generated_governor.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_page(self, relative: str, value: object) -> None:
        path = self.generated_pages / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_committees(self, value: object) -> None:
        self.generated_committees.parent.mkdir(parents=True, exist_ok=True)
        self.generated_committees.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_lawmakers(self, value: object) -> None:
        self.generated_lawmakers.parent.mkdir(parents=True, exist_ok=True)
        self.generated_lawmakers.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_calendar(self, value: object) -> None:
        self.generated_calendar.parent.mkdir(parents=True, exist_ok=True)
        self.generated_calendar.write_text(json.dumps(value), encoding="utf-8")

    def test_failed_candidate_preserves_active_release(self) -> None:
        self.build_release()
        before = (self.output / "current.json").read_bytes()
        self.write_generated_action("HB-1-actions.json", [{"vote": {"votes": "bad"}}])
        with self.assertRaisesRegex(ValueError, "vote.votes"):
            self.build_release()
        self.assertEqual((self.output / "current.json").read_bytes(), before)
        self.assertEqual(validate_release(self.output), [])

    def test_local_rollback_validates_and_retains_previous_pointer(self) -> None:
        first = self.build_release()
        self.write_generated_action("HB-1-actions.json", [{"description": "Changed"}])
        second = self.build_release()
        self.assertNotEqual(first["releaseId"], second["releaseId"])
        self.assertEqual(json.loads((self.output / "previous.json").read_text())["releaseId"], first["releaseId"])
        promote_release(self.output, first["releaseId"])
        self.assertEqual(json.loads((self.output / "current.json").read_text())["releaseId"], first["releaseId"])
        self.assertEqual(json.loads((self.output / "previous.json").read_text())["releaseId"], second["releaseId"])
        (self.output / "releases" / second["releaseId"] / "data/bills/hb-1.json").write_text("{}")
        with self.assertRaises(ValueError):
            promote_release(self.output, second["releaseId"])
        self.assertEqual(json.loads((self.output / "current.json").read_text())["releaseId"], first["releaseId"])

    def test_invalid_relationship_preserves_active_release(self) -> None:
        self.build_release()
        before = (self.output / "current.json").read_bytes()
        bills = json.loads(self.generated_bills.read_text())
        bills[0]["sponsor"] = {"name": "Unknown Sponsor"}
        self.write_generated_bills(bills)
        with self.assertRaisesRegex(ValueError, "unknown lawmaker 'Unknown Sponsor'"):
            self.build_release()
        self.assertEqual((self.output / "current.json").read_bytes(), before)
        self.assertEqual(validate_release(self.output), [])

    def test_rejects_entity_keys_that_escape_release_directories(self) -> None:
        self.write_generated_committees([{"key": "../../../outside", "name": "Unsafe"}])
        with self.assertRaisesRegex(ValueError, "Unsafe entity key"):
            self.build_release()
        self.assertFalse((self.output / "current.json").exists())

    def test_release_is_entity_scoped_and_valid(self) -> None:
        manifest = self.build_release()
        release = self.output / "releases" / manifest["releaseId"]
        bill = json.loads((release / "data/bills/hb-1.json").read_text())
        self.assertEqual(bill["actions"][0]["description"], "Generated introduced")
        self.assertTrue((release / "data/calendar/days/01-01-2027.json").exists())
        self.assertEqual(validate_release(self.output), [])

    def test_release_id_is_content_deterministic(self) -> None:
        site = self.root / "site"
        site.mkdir()
        (site / "index.html").write_text("Stable HTML")
        first = self.build_release()
        remote = build_deploy_manifest(site, self.output)
        second = self.build_release()
        self.assertEqual(first["releaseId"], second["releaseId"])
        self.assertEqual(diff_manifests(build_deploy_manifest(site, self.output), remote), ([], []))

    def test_timestamp_only_change_does_not_create_release(self) -> None:
        first = self.build_release()
        self.write("header.json", {"updateTime": "2027-01-01T00:20:00Z"})
        second = self.build_release()
        self.assertEqual(first["releaseId"], second["releaseId"])

    def test_document_indexes_are_included_and_validated(self) -> None:
        self.write_public_json(
            "document-index.json",
            {"bill-texts": {}, "amendments": {}, "fiscal-notes": {}, "legal-notes": {}, "veto-letters": {}},
        )
        (self.public / "bills-with-amendments.txt").write_text("HB-1\n", encoding="utf-8")

        manifest = self.build_release()
        release = self.output / "releases" / manifest["releaseId"]

        self.assertTrue((release / "data/documents/index.json").exists())
        self.assertTrue((release / "data/documents/bills-with-amendments.txt").exists())
        self.assertEqual(validate_release(self.output), [])

    def test_rejects_bad_document_index_in_release(self) -> None:
        self.write_public_json("document-index.json", {"amendments": []})
        (self.public / "bills-with-amendments.txt").write_text("HB-1\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "document index missing keys"):
            self.build_release()
        self.assertFalse((self.output / "current.json").exists())

    def test_prefers_generated_actions_when_available(self) -> None:
        self.write_generated_action("HB-1-actions.json", [{"description": "Generated action"}])

        manifest = self.build_release(generated_actions=self.generated_actions)
        release = self.output / "releases" / manifest["releaseId"]
        bill = json.loads((release / "data/bills/hb-1.json").read_text())

        self.assertEqual(bill["actions"], [{"id": "HB1-0001", "bill": "HB 1", "description": "Generated action"}])
        self.assertEqual(manifest["counts"]["generatedActionFiles"], 1)
        self.assertEqual(manifest["counts"]["actions"], 1)

    def test_uses_generated_bill_records_as_release_source(self) -> None:
        self.write_generated_bills(
            [
                {
                    "key": "hb-1",
                    "identifier": "HB 1",
                    "identifierLong": "House Bill 1",
                    "chamber": "house",
                    "title": "Generated title",
                    "session": "2",
                    "lcIdentifier": "LC0001",
                    "type": "budget bill",
                    "status": {
                        "key": "Became Law",
                        "step": "Passed",
                        "label": "",
                        "status": "became-law",
                        "statusAtSessionEnd": "became law",
                    },
                    "hasBeenSentToGovernor": True,
                    "sponsor": {"name": "Generated Lawmaker"},
                    "requestor": "Generated Requestor",
                    "subjects": ["Appropriations  (see also: State Finance)"],
                    "tags": ["generated-tag"],
                    "isMajorBill": True,
                    "majorBillCategory": "Generated category",
                    "explanation": "Generated explanation",
                    "billPageText": "Generated bill page text",
                    "articles": [
                        {
                            "title": "Generated article",
                            "link": "https://example.com/generated-article",
                        }
                    ],
                    "numArticles": 1,
                    "progress": [
                        {
                            "step": "introduced",
                            "status": "passed",
                            "statusLabel": "Introduced",
                            "statusDate": "01/01/2027",
                        }
                    ],
                    "vetoMemoUrl": "/veto-letters/HB-1/HB0001GovVeto.pdf",
                    "vetoPollUrl": "/veto-letters/HB-1/HB-1-Veto-Poll.pdf",
                    "vetoProgress": [
                        {
                            "step": "veto override poll",
                            "status": "passed",
                            "statusLabel": "Override poll sent",
                            "statusDate": "05/01/2025",
                        }
                    ],
                    "voteRequirements": ["SIMPLE"],
                    "voteMajorityRequired": "Simple",
                    "lawsUrl": "https://bills.legmt.gov/#/laws/bill/2/LC0001?open_tab=sum",
                    "deadlineCategory": "undefined",
                    "transmittalDeadline": "undefined",
                    "secondHouseReturnIfAmendedDeadline": "undefined",
                    "textUrl": "/bill-texts/HB-1/HB-1.pdf",
                    "fiscalNoteUrl": "/fiscal-notes/HB-1/HB0001_1.pdf",
                    "amendmentsUrl": "/amendments/HB-1/HB0001.001.001_Amendments-in-Context_final-full.pdf",
                    "legalNoteUrl": "/legal-notes/HB-1/HB0001_1.pdf",
                    "isOnCalendar": True,
                }
            ]
        )

        manifest = self.build_release(generated_bills=self.generated_bills)
        release = self.output / "releases" / manifest["releaseId"]
        collection = json.loads((release / "data/collections/bills.json").read_text())
        detail = json.loads((release / "data/bills/hb-1.json").read_text())

        self.assertEqual(collection[0]["title"], "Generated title")
        self.assertEqual(collection[0]["type"], "budget bill")
        self.assertEqual(collection[0]["status"]["key"], "Became Law")
        self.assertTrue(collection[0]["hasBeenSentToGovernor"])
        self.assertEqual(collection[0]["requestor"], "Generated Requestor")
        self.assertEqual(collection[0]["tags"], ["generated-tag"])
        self.assertTrue(collection[0]["isMajorBill"])
        self.assertEqual(collection[0]["majorBillCategory"], "Generated category")
        self.assertEqual(collection[0]["explanation"], "Generated explanation")
        self.assertEqual(collection[0]["billPageText"], "Generated bill page text")
        self.assertEqual(collection[0]["articles"][0]["title"], "Generated article")
        self.assertEqual(collection[0]["numArticles"], 1)
        self.assertEqual(collection[0]["progress"][0]["statusLabel"], "Introduced")
        self.assertEqual(collection[0]["vetoMemoUrl"], "/veto-letters/HB-1/HB0001GovVeto.pdf")
        self.assertEqual(collection[0]["vetoPollUrl"], "/veto-letters/HB-1/HB-1-Veto-Poll.pdf")
        self.assertEqual(collection[0]["vetoProgress"][0]["statusLabel"], "Override poll sent")
        self.assertEqual(collection[0]["textUrl"], "/bill-texts/HB-1/HB-1.pdf")
        self.assertEqual(collection[0]["fiscalNoteUrl"], "/fiscal-notes/HB-1/HB0001_1.pdf")
        self.assertEqual(collection[0]["amendmentsUrl"], "/amendments/HB-1/HB0001.001.001_Amendments-in-Context_final-full.pdf")
        self.assertEqual(collection[0]["legalNoteUrl"], "/legal-notes/HB-1/HB0001_1.pdf")
        self.assertTrue(collection[0]["isOnCalendar"])
        self.assertEqual(detail["title"], "Generated title")
        self.assertEqual(detail["status"]["key"], "Became Law")
        self.assertTrue(detail["hasBeenSentToGovernor"])
        self.assertEqual(detail["billPageText"], "Generated bill page text")
        self.assertEqual(detail["articles"][0]["title"], "Generated article")
        self.assertEqual(detail["numArticles"], 1)
        self.assertEqual(detail["progress"][0]["statusLabel"], "Introduced")
        self.assertEqual(detail["vetoMemoUrl"], "/veto-letters/HB-1/HB0001GovVeto.pdf")
        self.assertEqual(detail["vetoPollUrl"], "/veto-letters/HB-1/HB-1-Veto-Poll.pdf")
        self.assertEqual(detail["actions"], [{"id": "HB1-0001", "bill": "HB 1", "description": "Generated introduced"}])
        self.assertEqual(manifest["counts"]["generatedBillRecords"], 1)
        self.assertEqual(manifest["counts"]["generatedBillOverlays"], 1)

    def test_prefers_generated_article_page_data_when_available(self) -> None:
        self.write("articles.json", [{"title": "Legacy article"}])
        self.write_generated_articles([{"title": "Generated article"}])

        manifest = self.build_release(generated_articles=self.generated_articles)
        release = self.output / "releases" / manifest["releaseId"]
        articles = json.loads((release / "data/pages/articles.json").read_text())

        self.assertEqual(articles, [{"title": "Generated article"}])

    def test_requires_generated_article_page_data(self) -> None:
        self.write("articles.json", [{"title": "Legacy article"}])
        self.generated_articles.unlink()

        with self.assertRaises(FileNotFoundError):
            self.build_release()

    def test_prefers_generated_governor_page_data_when_available(self) -> None:
        self.write("governor.json", {"text": "Legacy text", "articles": []})
        self.write_generated_governor({"text": "Generated text", "articles": [{"title": "Generated article"}]})

        manifest = self.build_release(generated_governor=self.generated_governor)
        release = self.output / "releases" / manifest["releaseId"]
        governor = json.loads((release / "data/pages/governor.json").read_text())

        self.assertEqual(governor, {"text": "Generated text", "articles": [{"title": "Generated article"}]})

    def test_requires_generated_governor_page_data(self) -> None:
        self.write("governor.json", {"text": "Legacy text", "articles": []})
        self.generated_governor.unlink()

        with self.assertRaises(FileNotFoundError):
            self.build_release()

    def test_prefers_generated_chamber_page_data_when_available(self) -> None:
        self.write("house.json", {"text": "Legacy house", "leadership": []})
        self.write("senate.json", {"text": "Legacy senate", "leadership": []})
        self.write_generated_page("house.json", {"text": "Generated house", "leadership": [{"name": "House Leader"}]})
        self.write_generated_page("senate.json", {"text": "Generated senate", "leadership": [{"name": "Senate Leader"}]})

        manifest = self.build_release(generated_pages=self.generated_pages)
        release = self.output / "releases" / manifest["releaseId"]
        house = json.loads((release / "data/pages/house.json").read_text())
        senate = json.loads((release / "data/pages/senate.json").read_text())

        self.assertEqual(house["text"], "Generated house")
        self.assertEqual(senate["leadership"], [{"name": "Senate Leader"}])

    def test_requires_generated_chamber_page_data(self) -> None:
        self.write("house.json", {"text": "Legacy house", "leadership": []})
        self.write("senate.json", {"text": "Legacy senate", "leadership": []})
        (self.generated_pages / "house.json").unlink()

        with self.assertRaises(FileNotFoundError):
            self.build_release()

    def test_prefers_generated_static_page_data_when_available(self) -> None:
        self.write("contact.json", {"text": "Legacy contact"})
        self.write("participation.json", {"text": "Legacy participation"})
        self.write("process-annotations.json", [{"key": "legacy"}])
        self.write("bill-categories.json", [])
        self.write_generated_page("contact.json", {"text": "Generated contact"})
        self.write_generated_page("participation.json", {"text": "Generated participation"})
        self.write_generated_page("process-annotations.json", [{"key": "generated"}])
        self.write_generated_page("bill-categories.json", [{"category": "Generated"}])

        manifest = self.build_release(generated_pages=self.generated_pages)
        release = self.output / "releases" / manifest["releaseId"]

        self.assertEqual(
            json.loads((release / "data/pages/contact.json").read_text()),
            {"text": "Generated contact"},
        )
        self.assertEqual(
            json.loads((release / "data/pages/participation.json").read_text()),
            {"text": "Generated participation"},
        )
        self.assertEqual(
            json.loads((release / "data/pages/process-annotations.json").read_text()),
            [{"key": "generated"}],
        )
        self.assertEqual(
            json.loads((release / "data/pages/bill-categories.json").read_text()),
            [{"category": "Generated"}],
        )

    def test_prefers_generated_committees_when_available(self) -> None:
        self.write_generated_committees(
            [
                {
                    "key": "generated-committee",
                    "name": "Generated Committee",
                    "chamber": "joint",
                    "bills": [],
                    "members": [],
                }
            ]
        )

        manifest = self.build_release(generated_committees=self.generated_committees)
        release = self.output / "releases" / manifest["releaseId"]
        committees = json.loads((release / "data/collections/committees.json").read_text())
        detail = json.loads((release / "data/committees/generated-committee.json").read_text())

        self.assertEqual(committees[0]["name"], "Generated Committee")
        self.assertEqual(detail["chamber"], "joint")
        self.assertEqual(manifest["counts"]["committees"], 1)

    def test_prefers_generated_lawmakers_when_available(self) -> None:
        self.write_generated_lawmakers(
            [
                {
                    "key": "Generated-Lawmaker",
                    "name": "Generated Lawmaker",
                    "party": "D",
                    "chamber": "senate",
                    "district": "SD 1",
                }
            ]
        )

        manifest = self.build_release(generated_lawmakers=self.generated_lawmakers)
        release = self.output / "releases" / manifest["releaseId"]
        lawmakers = json.loads((release / "data/collections/lawmakers.json").read_text())
        detail = json.loads((release / "data/lawmakers/Generated-Lawmaker.json").read_text())

        self.assertEqual(lawmakers[0]["name"], "Generated Lawmaker")
        self.assertEqual(detail["district"], "SD 1")
        self.assertEqual(manifest["counts"]["lawmakers"], 1)

    def test_prefers_generated_calendar_when_available(self) -> None:
        self.write_generated_calendar(
            {
                "dateKeys": ["01-02-2027"],
                "dateMap": {
                    "01-02-2027": {
                        "key": "01-02-2027",
                        "date": "01/02/2027",
                        "billsInvolved": ["HB 1"],
                        "hearings": [],
                        "floorDebates": [],
                        "finalVotes": [],
                    }
                },
                "dates": [
                    {
                        "key": "01-02-2027",
                        "date": "01/02/2027",
                        "billsInvolved": ["HB 1"],
                        "hearings": [],
                        "floorDebates": [],
                        "finalVotes": [],
                    }
                ],
            }
        )

        manifest = self.build_release(generated_calendar=self.generated_calendar)
        release = self.output / "releases" / manifest["releaseId"]
        calendar_index = json.loads((release / "data/calendar/index.json").read_text())
        calendar_day = json.loads((release / "data/calendar/days/01-02-2027.json").read_text())

        self.assertEqual(calendar_index["dateKeys"], ["01-02-2027"])
        self.assertEqual(calendar_day["billsInvolved"], ["HB 1"])
        self.assertEqual(manifest["counts"]["calendarDays"], 1)

    def test_release_validates_action_vote_shape(self) -> None:
        self.write_generated_action(
            "HB-1-actions.json",
            [{"description": "Generated action", "vote": {
                "action": "HB1-0001", "bill": "HB 1",
                "votes": [{"name": "Generated Lawmaker", "option": "Y", "party": "I"}],
                "count": {"Y": 1, "N": 0},
                "gopCount": {"Y": 0, "N": 0}, "demCount": {"Y": 0, "N": 0},
            }}],
        )

        self.build_release(generated_actions=self.generated_actions)

        self.assertEqual(validate_release(self.output), [])

    def test_release_rejects_bad_action_vote_shape(self) -> None:
        self.write_generated_action(
            "HB-1-actions.json",
            [{"description": "Generated action", "vote": {"votes": "bad"}}],
        )

        with self.assertRaisesRegex(ValueError, "vote.votes is not an array"):
            self.build_release(generated_actions=self.generated_actions)
        self.assertFalse((self.output / "current.json").exists())


if __name__ == "__main__":
    unittest.main()
