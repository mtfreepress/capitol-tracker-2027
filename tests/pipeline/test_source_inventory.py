from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.source_inventory import build_source_inventory


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class SourceInventoryTest(unittest.TestCase):
    def test_reports_legacy_bill_coverage_from_acquired_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            legacy = root / "legacy"
            session_root = state / "sessions" / "2"

            write_json(
                session_root / "bills/list.json",
                [
                    {"billType": "HB", "billNumber": 2},
                    {"billType": "SB", "billNumber": 1},
                ],
            )
            write_json(
                session_root / "bills/records/HB-2.json",
                {"draft": {"billStatuses": [{"id": 1}, {"id": 2}]}},
            )
            write_json(
                session_root / "bills/records/SB-1.json",
                {"draft": {"billStatuses": []}},
            )
            write_json(session_root / "documents/metadata/bill-texts/HB-2.json", [])

            write_json(
                legacy / "bills.json",
                [
                    {"identifier": "HB 2"},
                    {"identifier": "HB 3"},
                ],
            )
            write_json(legacy / "bills/HB-2-actions.json", [])

            inventory = build_source_inventory(
                state=state,
                legacy=legacy,
                session_id=2,
            )

            self.assertEqual(inventory["counts"]["stateBills"], 2)
            self.assertEqual(inventory["counts"]["legacyBills"], 2)
            self.assertEqual(inventory["counts"]["matchedBills"], 1)
            self.assertEqual(inventory["counts"]["missingLegacyActionFiles"], 1)
            self.assertEqual(inventory["counts"]["matchedBillsWithStateStatuses"], 1)
            self.assertEqual(inventory["documentMetadata"]["bill-texts"], 1)
            self.assertIn("HB 3", inventory["missing"]["legacyActionFiles"])
            self.assertIn("SB 1", inventory["missing"]["stateBillsMissingFromLegacy"])
            self.assertIn("HB 3", inventory["missing"]["legacyBillsMissingFromState"])


if __name__ == "__main__":
    unittest.main()
