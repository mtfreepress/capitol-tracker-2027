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
            bill_parity = root / "bills.json"
            action_parity = root / "actions.json"
            vote_coverage = root / "votes.json"
            pipeline.write_text(
                json.dumps(
                    {
                        "seconds": 12.345,
                        "status": "failed",
                        "sourceHttp": {"requests": 9, "downloadedBytes": 1024, "notModified": 3, "staleFallbacks": 1},
                        "acquiredState": True,
                        "refreshedLegacyNormalizedData": False,
                        "phases": [{"name": "Validate", "seconds": 1.2, "status": "failed"}],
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
            action_parity.write_text(
                json.dumps(
                    {
                        "counts": {
                            "signatureMatches": 8,
                            "countMatches": 9,
                            "countMatchSignatureMismatches": 1,
                            "billsCompared": 12,
                        },
                        "mismatchFields": {"committee": 3},
                        "descriptionMismatches": [
                            {
                                "pair": "Hearing -> Committee Executive Action--Bill Passed",
                                "count": 2,
                            }
                        ],
                        "countDifferences": [
                            {"difference": 0, "bills": 9},
                            {"difference": 1, "bills": 3},
                        ],
                        "voteSources": {
                            "sourceStatusIdMatches": 11,
                            "billsWithLegacyVotes": 12,
                        },
                    }
                ),
                encoding="utf-8",
            )
            bill_parity.write_text(
                json.dumps(
                    {
                        "counts": {
                            "billsCompared": 12,
                        },
                        "fieldMismatches": {
                            "identifier": 0,
                            "title": 0,
                            "subjects": 5,
                        },
                    }
                ),
                encoding="utf-8",
            )
            vote_coverage.write_text(
                json.dumps(
                    {
                        "legacy": {"voteActions": 7},
                        "acquired": {"voteRecords": 3, "files": 2},
                    }
                ),
                encoding="utf-8",
            )

            summary = build_summary(
                pipeline_report=pipeline,
                current_release=current,
                source_coverage=coverage,
                bill_parity=bill_parity,
                action_parity=action_parity,
                vote_coverage=vote_coverage,
            )

            self.assertIn("Release: `abc123`", summary)
            self.assertIn("Pipeline status: failed", summary)
            self.assertIn("Failed phase: Validate", summary)
            self.assertIn("Source JSON HTTP requests (including retries): 9", summary)
            self.assertIn("Source JSON downloaded: 1.0 KiB", summary)
            self.assertIn("State acquisition: yes", summary)
            self.assertIn("Legacy normalized-data bridge: no", summary)
            self.assertIn("Source coverage: 10/12 legacy bills matched", summary)
            self.assertIn("Missing legacy action files: 1", summary)
            self.assertIn("Bill preview parity: 12 bills compared; 2/3 generated fields match legacy exactly", summary)
            self.assertIn("Bill preview mismatch fields: subjects=5", summary)
            self.assertIn("Action normalization signature matches: 8/12 bills", summary)
            self.assertIn("Action count matches: 9/12 bills", summary)
            self.assertIn("Action count-match/signature-mismatch bills: 1", summary)
            self.assertIn("Action mismatch fields: committee=3", summary)
            self.assertIn(
                "Top action description mismatches: Hearing -> Committee Executive Action--Bill Passed (2)",
                summary,
            )
            self.assertIn("Action count difference distribution: 0=9, 1=3", summary)
            self.assertIn("Vote source status-ID matches: 11/12 bills with legacy votes", summary)
            self.assertIn("Legacy vote-attached actions: 7", summary)
            self.assertIn("Acquired vote records: 3 across 2 bill files", summary)
            self.assertIn("| Validate | 1.2s |", summary)


if __name__ == "__main__":
    unittest.main()
