from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.report import build_summary, format_bytes


class PipelineReportTest(unittest.TestCase):
    def test_formats_bytes(self) -> None:
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(1536), "1.5 KiB")

    def test_builds_markdown_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pipeline = root / "pipeline.json"
            current = root / "current.json"
            coverage = root / "coverage.json"
            pipeline.write_text(
                json.dumps(
                    {
                        "seconds": 12.345,
                        "acquiredState": True,
                        "refreshedLegacyNormalizedData": False,
                        "phases": [{"name": "Validate", "seconds": 1.2}],
                    }
                ),
                encoding="utf-8",
            )
            current.write_text(
                json.dumps({"releaseId": "abc123"}),
                encoding="utf-8",
            )
            coverage.write_text(
                json.dumps(
                    {
                        "counts": {
                            "matchedBills": 10,
                            "legacyBills": 12,
                            "missingLegacyActionFiles": 1,
                        }
                    }
                ),
                encoding="utf-8",
            )

            summary = build_summary(
                pipeline_report=pipeline,
                current_release=current,
                source_coverage=coverage,
            )

            self.assertIn("Release: `abc123`", summary)
            self.assertIn("State acquisition: yes", summary)
            self.assertIn("Legacy normalized-data bridge: no", summary)
            self.assertIn("Source coverage: 10/12 legacy bills matched", summary)
            self.assertIn("Missing legacy action files: 1", summary)
            self.assertIn("| Validate | 1.2s |", summary)


if __name__ == "__main__":
    unittest.main()
