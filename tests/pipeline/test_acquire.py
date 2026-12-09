from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from packages.interface.acquire import (
    bill_identifier,
    bill_list_record,
    validate_bills_response,
    write_bill_snapshot,
)
from packages.interface.session import SessionConfig, load_session_config


class SessionConfigTest(unittest.TestCase):
    def test_rejects_invalid_session_ids_dates_and_input_paths(self) -> None:
        from packages.interface.session import DEFAULT_SESSION_CONFIG
        data = json.loads(DEFAULT_SESSION_CONFIG.read_text())
        for changes in (
            {"schemaVersion": True}, {"sessionId": True}, {"sessionYear": -1},
            {"sineDieDate": "20250430"},
            {"inputFiles": {"lawmakerRoster": "../outside.json"}},
            {"inputFiles": {"lawmakerRoster": "/tmp/outside.json"}},
            {"inputFiles": {"lawmakerRoster": "src/data/lawmakers.json"}},
        ):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "session.json"
                path.write_text(json.dumps({**data, **changes}))
                with self.assertRaises(ValueError):
                    load_session_config(path)

    def test_loads_validated_session_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.json"
            path.write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "sessionId": 2,
                        "sessionOrdinal": 20251,
                        "legislatureOrdinal": 69,
                        "sessionYear": 2025,
                        "siteYear": 2027,
                        "sineDieDate": "2025-04-30",
                    }
                )
            )
            config = load_session_config(path)
            self.assertEqual(config.session_id, 2)
            self.assertEqual(config.site_year, 2027)
            self.assertEqual(config.sine_die_date.isoformat(), "2025-04-30")


class BillsAcquisitionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = SessionConfig(2, 20251, 69, 2025, 2027, date.fromisoformat("2025-04-30"))
        self.bill = {
            "id": 10,
            "billNumber": 2,
            "billType": {"code": "HB"},
            "draft": {"draftNumber": "LC0010"},
        }

    def test_builds_legacy_compatible_bill_list_records(self) -> None:
        self.assertEqual(bill_identifier(self.bill), "HB 2")
        self.assertEqual(
            bill_list_record(self.bill),
            {"lc": "LC0010", "id": 10, "billType": "HB", "billNumber": 2},
        )

    def test_rejects_truncated_api_response(self) -> None:
        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate_bills_response({"content": [self.bill], "totalElements": 2})

    def test_writes_raw_list_and_split_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            summary = write_bill_snapshot(
                {"content": [self.bill], "totalElements": 1},
                self.config,
                state,
            )
            root = state / "sessions/2/bills"
            self.assertEqual(summary["listedBills"], 1)
            self.assertTrue((root / "raw.json").exists())
            self.assertTrue((root / "list.json").exists())
            self.assertTrue((root / "records/HB-2.json").exists())

            (root / "records/stale.json").write_text("{}")
            write_bill_snapshot(
                {"content": [self.bill], "totalElements": 1},
                self.config,
                state,
            )
            self.assertFalse((root / "records/stale.json").exists())


if __name__ == "__main__":
    unittest.main()
