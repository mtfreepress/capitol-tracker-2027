from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from packages.interface.cache import HttpArtifactCache


class HttpCacheTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        with patch.dict("os.environ", {}, clear=True):
            self.cache = HttpArtifactCache(Path(self.temporary.name))
        self.cache.put_json("bill", {"id": 1})

    def test_invalid_response_does_not_poison_cached_json(self) -> None:
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"<html>upstream error</html>"
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(json.JSONDecodeError):
                self.cache.fetch_json("bill", "https://example.com/bill")
        self.assertEqual(self.cache.read_json("bill"), {"id": 1})
        self.assertEqual(self.cache.metrics["requests"], 1)
        # The last valid object must survive restarting the process, too.
        with patch.dict("os.environ", {}, clear=True):
            reopened = HttpArtifactCache(self.cache.root)
        self.assertEqual(reopened.read_json("bill"), {"id": 1})

    def test_not_modified_response_uses_cached_data(self) -> None:
        error = urllib.error.HTTPError("https://example.com", 304, "Not Modified", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            value, changed = self.cache.fetch_json("bill", "https://example.com/bill")
        self.assertEqual(value, {"id": 1})
        self.assertFalse(changed)
        self.assertEqual(self.cache.metrics["notModified"], 1)
        self.assertEqual(self.cache.metrics["staleFallbacks"], 0)

    def test_reconciliation_refetches_without_validators(self) -> None:
        self.cache._store("bill", b'{"id":1}', source_url="https://example.com/bill",
                          etag='"old"', last_modified="yesterday")
        with patch.dict("os.environ", {"CAPITOL_ACQUISITION_MODE": "reconcile"}):
            cache = HttpArtifactCache(self.cache.root)
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {}
        response.read.return_value = b'{"id":2}'
        with patch("urllib.request.urlopen", return_value=response) as fetch:
            value, changed = cache.fetch_json("bill", "https://example.com/bill")
        headers = {key.lower() for key in fetch.call_args.args[0].headers}
        self.assertNotIn("if-none-match", headers)
        self.assertNotIn("if-modified-since", headers)
        self.assertEqual(value, {"id": 2})
        self.assertTrue(changed)

    def test_reconciliation_failure_preserves_cache_but_rejects_fallback(self) -> None:
        with patch.dict("os.environ", {"CAPITOL_ACQUISITION_MODE": "reconcile"}):
            cache = HttpArtifactCache(self.cache.root)
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(RuntimeError):
                cache.fetch_json("bill", "https://example.com/bill", attempts=1)
        self.assertEqual(cache.read_json("bill"), {"id": 1})
        self.assertEqual(cache.metrics["staleFallbacks"], 0)

    def test_rate_limit_retries_after_the_requested_delay(self):
        error = urllib.error.HTTPError('https://example.com', 429, 'Too Many Requests', {'Retry-After': '3'}, None)
        response = MagicMock(); response.__enter__.return_value = response
        response.headers = {}; response.read.return_value = b'{"id":2}'
        with patch('urllib.request.urlopen', side_effect=[error, response]), patch('time.sleep') as sleep:
            value, changed = self.cache.fetch_json('bill', 'https://example.com/bill', attempts=2)
        self.assertEqual(value, {'id': 2}); self.assertTrue(changed)
        sleep.assert_called_once_with(3)
        self.assertEqual(self.cache.metrics['requests'], 2)

    def test_reconciliation_rejects_unrequested_not_modified(self) -> None:
        with patch.dict("os.environ", {"CAPITOL_ACQUISITION_MODE": "reconcile"}):
            cache = HttpArtifactCache(self.cache.root)
        error = urllib.error.HTTPError("https://example.com", 304, "Not Modified", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(urllib.error.HTTPError):
                cache.fetch_json("bill", "https://example.com/bill")

    def test_retries_and_stale_fallback_are_counted(self) -> None:
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")), patch("time.sleep"):
            value, changed = self.cache.fetch_json("bill", "https://example.com/bill", attempts=3)
        self.assertEqual(value, {"id": 1})
        self.assertFalse(changed)
        self.assertEqual(self.cache.metrics["requests"], 3)
        self.assertEqual(self.cache.metrics["staleFallbacks"], 1)


if __name__ == "__main__":
    unittest.main()
