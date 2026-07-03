from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.interface.legacy_normalized import (
    DATA_FILES,
    bill_identifier,
    refresh_legacy_normalized_data,
)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class LegacyNormalizedRefreshTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.remote = self.root / "remote"
        self.source = self.root / "src-data"
        self.public = self.root / "public"

        for name in DATA_FILES:
            write_json(self.remote / "output/data" / name, {"name": name})
        write_json(
            self.remote / "interface/list-bills-2.json",
            [{"billType": "HB", "billNumber": 2}],
        )
        write_json(self.remote / "output/data/bills/HB-2-actions.json", [])
        write_json(
            self.remote / "output/document-index.json",
            {"amendments": {}, "fiscal-notes": {}, "legal-notes": {}, "veto-letters": {}},
        )
        (self.remote / "output/bills-with-amendments.txt").write_text(
            "HB-2\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_formats_bill_identifier_for_action_files(self) -> None:
        self.assertEqual(bill_identifier({"billType": "HB", "billNumber": 2}), "HB-2")

    def test_refreshes_from_local_fixture_url(self) -> None:
        summary = refresh_legacy_normalized_data(
            base_url=self.remote.as_uri(),
            source=self.source,
            public=self.public,
            concurrency=1,
            verbose=False,
        )

        self.assertEqual(summary["dataFiles"], len(DATA_FILES))
        self.assertEqual(summary["actionFiles"], 1)
        self.assertTrue((self.source / "bills.json").exists())
        self.assertTrue((self.source / "bills/HB-2-actions.json").exists())
        self.assertTrue((self.public / "document-index.json").exists())
        self.assertEqual(
            (self.public / "bills-with-amendments.txt").read_text(encoding="utf-8"),
            "HB-2\n",
        )

    def test_rejects_non_array_action_file(self) -> None:
        write_json(self.remote / "output/data/bills/HB-2-actions.json", {"bad": True})

        with self.assertRaisesRegex(ValueError, "must contain an array"):
            refresh_legacy_normalized_data(
                base_url=self.remote.as_uri(),
                source=self.source,
                public=self.public,
                concurrency=1,
                verbose=False,
            )


if __name__ == "__main__":
    unittest.main()
