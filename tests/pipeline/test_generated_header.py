import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages.data.generated_header import build_header
from packages.interface.cache import HttpArtifactCache


class GeneratedHeaderTest(unittest.TestCase):
    def test_uses_only_current_session_and_shared_people_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            (state / "http").mkdir()
            (state / "http/index.json").write_text(json.dumps({
                "sessions/2/bills": {"fetched_at": "2026-01-03T00:00:00Z", "changed_at": "2026-01-01T00:00:00Z"},
                "legislators/list": {"fetched_at": "2026-01-02T00:00:00Z"},
                "sessions/3/bills": {"fetched_at": "2027-01-01T00:00:00Z"},
            }))
            self.assertEqual(build_header(state, 2), {"updateTime": "2026-01-02T00:00:00+00:00"})

    def test_identical_responses_preserve_content_timestamp(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {}, clear=True):
            state = Path(directory)
            cache = HttpArtifactCache(state / "http")
            first = cache.put_json("sessions/2/bills", {"id": 1})
            second = cache.put_json("sessions/2/bills", {"id": 1})
            self.assertEqual(first.changed_at, second.changed_at)
            self.assertEqual(build_header(state, 2)["updateTime"], first.changed_at)

    def test_missing_provenance_does_not_invent_current_time(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            (state / "http").mkdir()
            (state / "http/index.json").write_text("{}")
            with self.assertRaises(ValueError):
                build_header(state, 2)
