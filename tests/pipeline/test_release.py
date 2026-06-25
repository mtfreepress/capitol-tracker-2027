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


if __name__ == "__main__":
    unittest.main()
