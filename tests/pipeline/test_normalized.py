from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from packages.data.normalized import validate_normalized_inputs


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class NormalizedInputValidationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.source = self.root / "src-data"
        self.public = self.root / "public"
        self.bill = {
            "key": "hb-2",
            "identifier": "HB 2",
            "title": "Budget bill",
            "type": "House Bill",
            "status": "In process",
            "progress": 50,
        }

        write_json(self.source / "bills.json", [self.bill])
        write_json(
            self.source / "lawmakers.json",
            [
                {
                    "key": "jane-doe",
                    "name": "Jane Doe",
                    "party": "D",
                    "chamber": "House",
                    "district": "HD 1",
                }
            ],
        )
        write_json(
            self.source / "committees.json",
            [
                {
                    "key": "house-tax",
                    "name": "House Taxation",
                    "chamber": "House",
                    "bills": [],
                }
            ],
        )
        write_json(
            self.source / "calendar.json",
            {
                "dates": [{"key": "2027-01-04", "date": "2027-01-04"}],
                "dateMap": {"2027-01-04": {"key": "2027-01-04"}},
            },
        )
        write_json(self.source / "header.json", {"updateTime": "2027-01-04T12:00:00Z"})
        write_json(self.source / "bills/HB-2-actions.json", [])
        write_json(
            self.public / "document-index.json",
            {"bill-texts": {}, "amendments": {}, "fiscal-notes": {}, "legal-notes": {}, "veto-letters": {}},
        )
        (self.public / "bills-with-amendments.txt").parent.mkdir(parents=True, exist_ok=True)
        (self.public / "bills-with-amendments.txt").write_text("", encoding="utf-8")

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_validates_minimum_normalized_inputs(self) -> None:
        self.assertEqual(validate_normalized_inputs(self.source, self.public), [])

    def test_requires_bill_action_files(self) -> None:
        (self.source / "bills/HB-2-actions.json").unlink()

        errors = validate_normalized_inputs(self.source, self.public)

        self.assertTrue(any("missing bill action files for HB 2" in error for error in errors))

    def test_rejects_duplicate_collection_keys(self) -> None:
        write_json(self.source / "bills.json", [self.bill, self.bill])

        errors = validate_normalized_inputs(self.source, self.public)

        self.assertTrue(any("duplicate key: hb-2" in error for error in errors))

    def test_rejects_bad_document_index_shape(self) -> None:
        write_json(self.public / "document-index.json", {"amendments": []})

        errors = validate_normalized_inputs(self.source, self.public)

        self.assertTrue(any("missing keys" in error for error in errors))
        self.assertTrue(any("amendments must be an object" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
