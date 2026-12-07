import json
import tempfile
import unittest
from pathlib import Path

from packages.data.source_normalization import review


class SourceNormalizationTest(unittest.TestCase):
    def test_changed_upstream_labels_block_generation_and_retain_result_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            records = state / "sessions/2/bills/records"
            records.mkdir(parents=True)
            path = records / "HB-1.json"
            path.write_text(json.dumps({"draft": {"billStatuses": [{
                "id": 12, "result": "NEW_UNKNOWN_RESULT", "billStatusCode": {
                    "name": "(H) 2nd Reading", "billProgressCategory": {"description": "Progress Stopped"}
                }
            }]}}))
            result = review(state, 2)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["unmappedBillStatusCategories"], {"Progress Stopped": 1})
            self.assertEqual(result["unmappedActionDescriptions"], {"2nd Reading": 1})
            self.assertEqual(result["examples"][0]["result"], "NEW_UNKNOWN_RESULT")
            path.write_text(json.dumps({"draft": {"billStatuses": [{"billStatusCode": {
                "name": "(H) 2nd Reading Passed", "billProgressCategory": {"description": "Became Law"}
            }}]}}))
            self.assertEqual(review(state, 2)["status"], "succeeded")

    def test_empty_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                review(Path(directory), 2)
