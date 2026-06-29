from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.release import build_release
from packages.data.validate import validate_release


class ReleaseBuilderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.public = self.root / "public"
        self.output = self.root / "artifacts"
        self.generated_actions = self.root / "generated-actions"
        self.generated_bills = self.root / "generated-bills.json"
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
        self.write("header.json", {"updateTime": "2027-01-01T00:00:00Z"})
        self.write("bills/HB-1-actions.json", [{"description": "Introduced"}])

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
        path = self.generated_actions / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_generated_bills(self, value: object) -> None:
        self.generated_bills.parent.mkdir(parents=True, exist_ok=True)
        self.generated_bills.write_text(json.dumps(value), encoding="utf-8")

    def test_release_is_entity_scoped_and_valid(self) -> None:
        manifest = build_release(self.source, self.public, self.output)
        release = self.output / "releases" / manifest["releaseId"]
        bill = json.loads((release / "data/bills/hb-1.json").read_text())
        self.assertEqual(bill["actions"][0]["description"], "Introduced")
        self.assertTrue((release / "data/calendar/days/01-01-2027.json").exists())
        self.assertEqual(validate_release(self.output), [])

    def test_release_id_is_content_deterministic(self) -> None:
        first = build_release(self.source, self.public, self.output)
        second = build_release(self.source, self.public, self.output)
        self.assertEqual(first["releaseId"], second["releaseId"])

    def test_timestamp_only_change_does_not_create_release(self) -> None:
        first = build_release(self.source, self.public, self.output)
        self.write("header.json", {"updateTime": "2027-01-01T00:20:00Z"})
        second = build_release(self.source, self.public, self.output)
        self.assertEqual(first["releaseId"], second["releaseId"])

    def test_document_indexes_are_included_and_validated(self) -> None:
        self.write_public_json(
            "document-index.json",
            {"bill-texts": {}, "amendments": {}, "fiscal-notes": {}, "legal-notes": {}},
        )
        (self.public / "bills-with-amendments.txt").write_text("HB-1\n", encoding="utf-8")

        manifest = build_release(self.source, self.public, self.output)
        release = self.output / "releases" / manifest["releaseId"]

        self.assertTrue((release / "data/documents/index.json").exists())
        self.assertTrue((release / "data/documents/bills-with-amendments.txt").exists())
        self.assertEqual(validate_release(self.output), [])

    def test_rejects_bad_document_index_in_release(self) -> None:
        self.write_public_json("document-index.json", {"amendments": []})
        (self.public / "bills-with-amendments.txt").write_text("HB-1\n", encoding="utf-8")

        build_release(self.source, self.public, self.output)
        errors = validate_release(self.output)

        self.assertTrue(any("document index missing keys" in error for error in errors))
        self.assertTrue(
            any("document index amendments is not an object" in error for error in errors)
        )

    def test_prefers_generated_actions_when_available(self) -> None:
        self.write_generated_action("HB-1-actions.json", [{"description": "Generated action"}])

        manifest = build_release(
            self.source,
            self.public,
            self.output,
            self.generated_actions,
        )
        release = self.output / "releases" / manifest["releaseId"]
        bill = json.loads((release / "data/bills/hb-1.json").read_text())

        self.assertEqual(bill["actions"], [{"description": "Generated action"}])
        self.assertEqual(manifest["counts"]["generatedActionFiles"], 1)
        self.assertEqual(manifest["counts"]["actions"], 1)

    def test_overlays_source_derived_bill_fields_when_available(self) -> None:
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
                    "sponsor": {"name": "Generated Sponsor"},
                    "subjects": ["Appropriations  (see also: State Finance)"],
                    "voteRequirements": ["SIMPLE"],
                    "voteMajorityRequired": "Simple",
                    "lawsUrl": "https://bills.legmt.gov/#/laws/bill/2/LC0001?open_tab=sum",
                }
            ]
        )

        manifest = build_release(
            self.source,
            self.public,
            self.output,
            generated_bills=self.generated_bills,
        )
        release = self.output / "releases" / manifest["releaseId"]
        collection = json.loads((release / "data/collections/bills.json").read_text())
        detail = json.loads((release / "data/bills/hb-1.json").read_text())

        self.assertEqual(collection[0]["title"], "Generated title")
        self.assertEqual(collection[0]["type"], "budget bill")
        self.assertEqual(collection[0]["status"], {"key": "Drafting"})
        self.assertEqual(detail["title"], "Generated title")
        self.assertEqual(detail["actions"], [{"description": "Introduced"}])
        self.assertEqual(manifest["counts"]["generatedBillOverlays"], 1)

    def test_release_validates_action_vote_shape(self) -> None:
        self.write_generated_action(
            "HB-1-actions.json",
            [{"description": "Generated action", "vote": {"votes": [{"name": "Jane Doe"}]}}],
        )

        build_release(
            self.source,
            self.public,
            self.output,
            self.generated_actions,
        )

        self.assertEqual(validate_release(self.output), [])

    def test_release_rejects_bad_action_vote_shape(self) -> None:
        self.write_generated_action(
            "HB-1-actions.json",
            [{"description": "Generated action", "vote": {"votes": "bad"}}],
        )

        build_release(
            self.source,
            self.public,
            self.output,
            self.generated_actions,
        )
        errors = validate_release(self.output)

        self.assertTrue(any("vote.votes is not an array" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
