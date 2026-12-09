import json
import tempfile
import unittest
from pathlib import Path

from packages.data.source_validate import validate_sources
from packages.interface.documents import DOCUMENT_TYPES


class SourceValidationTest(unittest.TestCase):
    def test_distinguishes_empty_source_results_from_missing_acquisition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            session = state / "sessions/2"
            def write(path, value):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value))
            write(session / "bills/list.json", [{"billType": "HB", "billNumber": 1}])
            write(state / "legislators/lookup.json", {})
            write(session / "bills/records/HB-1.json", {})
            write(session / "votes/HB-1.json", [])
            write(session / "executive-actions/HB-1.json", [])
            for kind in DOCUMENT_TYPES:
                write(session / f"documents/metadata/{kind}/HB-1.json", [])
            self.assertEqual(validate_sources(state, root / "docs", 2), [])
            write(session / "documents/metadata/amendments/HB-1.json", {})
            self.assertTrue(any("expected array" in error for error in validate_sources(state, root / "docs", 2)))
            (session / "votes/HB-1.json").unlink()
            self.assertTrue(any("votes" in error for error in validate_sources(state, root / "docs", 2)))
            write(session / "documents/metadata/bill-texts/HB-1.json", [{"id": 1, "fileName": "bill.pdf"}])
            self.assertTrue(any("Missing acquired document" in error for error in validate_sources(state, root / "docs", 2)))
