"""Synthetic, socket-free tests. No runtime credentials or captured responses."""

import json
import secrets
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

from packages.transcripts import Client, TranscriptError
from packages.transcripts.__main__ import main
from packages.transcripts.transport import Transport

ASSET = "12345678-1111-4444-8888-000000000001"
BASE = "http://127.0.0.1:8765/v1"
REV = "a" * 64
CTX = "b" * 64
KEY = "test:meeting"
NAV = {
    "schema_version": "1.0",
    "meeting_key": KEY,
    "asset_uuid": ASSET,
    "revision": REV,
    "context_revision": CTX,
    "sections": [],
}


def page(i=1, cursor=None, **changes):
    result = {
        "schema_version": "1.0",
        "asset_uuid": ASSET,
        "meeting_key": KEY,
        "revision": REV,
        "section": None,
        "context_revision": None,
        "public": False,
        "editorial_status": "unreviewed",
        "source_kind": "asr_audio",
        "format": "display",
        "provider": "test",
        "model": "test",
        "timeline_status": "estimated",
        "duration_ms": 1000,
        "audio_coverage": "complete",
        "speech_coverage": "unverified",
        "source_video_url": "https://example.invalid/video",
        "speakers": [{"id": 1, "name": None, "attribution_status": "unknown"}],
        "next_after": cursor,
        "turns": [
            {
                "id": i,
                "speaker": 1,
                "text": "private-test-payload",
                "display_text": None,
                "boundary": False,
                "start_ms": 100 * i,
                "end_ms": 100 * i + 1,
            }
        ],
    }
    result.update(changes)
    return result


def occurrences(context=CTX, **changes):
    item = {
        "asset_uuid": ASSET,
        "revision": REV,
        "context_revision": context,
        "id": "one & two",
        "kind": "reading",
        "label": "joint",
        "bills": [{"session_id": 3, "bill_id": i} for i in (12, 13)],
        "start_ms": 100,
        "end_ms": 200,
        "alignment": "estimated",
        "meeting_key": KEY,
    }
    item.update(changes)
    return {"schema_version": "1.0", "occurrences": [item]}


def client(*replies):
    fake = Mock()
    fake.get.side_effect = replies
    return Client(fake, limit=1)


class TranscriptTests(unittest.TestCase):
    def test_states_and_interim(self):
        states = ["archive_pending", "not_started", "prepared", "processing", "needs_review", "ready"]
        records = [
            {"asset_uuid": ASSET, "item_uuid": None, "state": s, "revision": None, "source_video_url": None}
            for s in states
        ]
        m = {
            "meeting_key": KEY,
            "meeting_id": 4,
            "session_id": None,
            "legislature_id": 3,
            "title": "test",
            "committee_code": "T",
            "day": "2027-01-05",
            "recordings": records,
        }
        result = {"schema_version": "1.0", "meetings": [m]}
        c = client(result)
        loaded = c.read_meeting(KEY)
        self.assertIsNone(loaded.meeting.session_id)
        self.assertEqual([link.recording.state for link in loaded.recordings], states)
        self.assertTrue(all(link.result is None for link in loaded.recordings))
        self.assertEqual(c.transport.get.call_count, 1)
        m["recordings"] = []
        self.assertEqual(client(result).read_meeting(KEY).recordings, ())
        result["meetings"] = []
        self.assertEqual(client(result).discover(m["day"]), ())

    def test_pins_and_cursor(self):
        c = client(NAV, page(2, 2, extension={"ignored": True}), page(9))
        result = c.read_recording(ASSET).transcript
        self.assertTrue(result.complete)
        self.assertEqual([t.id for t in result.turns], [2, 9])
        self.assertEqual(result.metadata.timeline_status, "estimated")
        self.assertNotIn("private-test-payload", repr(result.turns))
        first, second = [call.args[1] for call in c.transport.get.call_args_list[1:]]
        self.assertEqual(first, {"format": "display", "revision": REV, "limit": 1})
        self.assertEqual(second, dict(first, after=2))

    def test_fail_closed_after_page_one(self):
        bad = [
            page(1),
            page(2),
            page(3, 2),
            page(3, 4),
            page(3, 3, turns=[]),
            page(3, revision="c" * 64),
            page(3, section="other"),
            page(3, context_revision=CTX),
            page(3, asset_uuid="22345678-1111-4444-8888-000000000001"),
            page(3, speakers=[{"id": 1, "name": "private", "attribution_status": "verified"}]),
            page(3, attribution_revision=REV),
            page(3, meeting_key="different"),
            page(3, model="other"),
            page(3, public=0),
            page(3, format="compact"),
            page(3, schema_version="2.0"),
            page(3, duration_ms=True),
            page(3, next_after=False),
        ]
        missing = page(3)
        del missing["next_after"]
        bad.append(missing)
        for i, invalid in enumerate(bad):
            with self.subTest(index=i), self.assertRaisesRegex(TranscriptError, "invalid_response"):
                client(NAV, page(2, 2), invalid).read_recording(ASSET)
        for code in ("credentials", "temporary_unavailability", "unavailable"):
            with self.assertRaisesRegex(TranscriptError, code):
                client(NAV, page(2, 2), TranscriptError(code)).read_recording(ASSET)

    def test_context_restart_and_boundaries(self):
        new = "c" * 64
        first = page(1, 1, section="one & two", context_revision=CTX)
        final = page(1, section="one & two", context_revision=new)
        final["turns"][0].update(boundary=True, end_ms=300)
        changed = TranscriptError("context_changed", 409)
        c = client(occurrences(), first, changed, occurrences(new), final)
        (result,) = c.read_bill(3, 12)
        self.assertEqual(len(result.occurrence.bills), 2)
        self.assertEqual(len(result.transcript.turns), 1)
        self.assertTrue(result.transcript.turns[0].boundary)
        self.assertEqual(
            c.transport.get.call_args.args[1],
            {
                "format": "display",
                "revision": REV,
                "limit": 1,
                "section": "one & two",
                "context_revision": new,
            },
        )
        c = client(occurrences(), changed, occurrences(new), changed)
        with self.assertRaisesRegex(TranscriptError, "context_changed"):
            c.read_bill(3, 12)
        self.assertEqual(c.transport.get.call_count, 4)
        for invalid in (page(2, section="one & two", context_revision=CTX), page(), final):
            with self.assertRaises(TranscriptError):
                client(occurrences(), invalid).read_bill(3, 12)

    def test_unresolved_and_withdrawal(self):
        c = client(occurrences(start_ms=None, end_ms=None))
        (result,) = c.read_bill(3, 12)
        self.assertEqual(result.occurrence.asset_uuid, ASSET)
        self.assertEqual(result.unavailable, "unresolved_bounds")
        self.assertIsNone(result.transcript)
        self.assertEqual(c.transport.get.call_count, 1)
        for code in ("unresolved_bounds", "transcript_not_ready", "unavailable"):
            c = client(
                occurrences(), page(1, 1, section="one & two", context_revision=CTX), TranscriptError(code)
            )
            (result,) = c.read_bill(3, 12)
            self.assertIsNone(result.transcript)
            self.assertEqual(result.unavailable, code)
        with self.assertRaises(TranscriptError):
            client(occurrences()).read_bill(3, 208)

    def test_withdrawal_invalidates_earlier_reading(self):
        nav = occurrences()
        one = nav["occurrences"][0]
        nav["occurrences"].extend([dict(one, id="two"), dict(one, id="three")])
        c = client(nav, page(1, section=one["id"], context_revision=CTX), TranscriptError("unavailable", 404))
        results = c.read_bill(3, 12)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(r.transcript is None and r.unavailable == "unavailable" for r in results))
        self.assertEqual(c.transport.get.call_count, 3)

    def test_private_transport(self):
        token = secrets.token_hex(32)
        for url in (
            "http://example.org/v1",
            "https://example.org/v2",
            "http://127.0.0.1.invalid/v1",
            "https://user@example.org/v1",
            BASE + "?x=/v1",
            "http://[::2]/v1",
        ):
            with self.assertRaisesRegex(TranscriptError, "configuration"):
                Transport(url, token)
        for limit in (0, 501, True):
            with self.assertRaises(TranscriptError):
                Client(Mock(), limit=limit)
        transport = Transport("https://example.invalid/private/v1", token)
        with patch("packages.transcripts.transport.HTTPSConnection") as connect:
            conn = connect.return_value
            conn.getresponse.return_value.__enter__.return_value.status = 302
            with self.assertRaisesRegex(TranscriptError, "unexpected_status"):
                transport.get(("meetings", "a/b ?:"), {"section": "a&b"})
            method, target = conn.request.call_args.args
            self.assertEqual((method, target), ("GET", "/private/v1/meetings/a%2Fb%20%3F%3A?section=a%26b"))
            self.assertTrue(connect.call_args.kwargs["context"].check_hostname)
            self.assertTrue(conn.request.call_args.kwargs["headers"]["Authorization"] == "Bearer " + token)
            self.assertEqual(connect.call_count, 1)

    @patch("packages.transcripts.transport.sleep")
    def test_retries_and_conditionals(self, pause):
        t = Transport(BASE, secrets.token_hex(32))
        ok = (200, b'{"schema_version":"1.0","meetings":[]}', '"abc"')
        unchanged = (304, b"", '"abc"')
        with patch.object(t, "_get", side_effect=[TimeoutError(), (503, b"", None), ok, unchanged]) as get:
            self.assertEqual(Client(t).discover("2027-01-05", revalidate=True), ())
            self.assertEqual(get.call_args.args, ("/v1/meetings?date=2027-01-05", '"abc"'))
            self.assertEqual(pause.call_count, 2)
        with patch.object(t, "_get", side_effect=TimeoutError()) as get:
            with self.assertRaisesRegex(TranscriptError, "temporary_unavailability"):
                Client(t).discover("2027-01-05")
            self.assertEqual(get.call_count, 3)
        for response, code in [
            (unchanged, "unexpected_status"),
            ((405, b"", None), "integration_error"),
            ((409, b'{"error":"context_changed"}', None), "context_changed"),
            ((409, b'{"error":"private-test-payload"}', None), "conflict"),
            ((404, b"", None), "unavailable"),
        ]:
            with (
                patch.object(t, "_get", return_value=response),
                self.assertRaisesRegex(TranscriptError, code),
            ):
                t.get(("meetings",))
        with (
            patch.object(t, "_get", side_effect=[ok, (401, b"", None)]),
            self.assertRaisesRegex(TranscriptError, "credentials"),
        ):
            Client(t).discover("2027-01-05", revalidate=True)

    def test_no_payload_in_cli(self):
        output = StringIO()
        with (
            patch("sys.argv", ["client", "--smoke", "recording", ASSET]),
            redirect_stdout(output),
            patch.object(
                Transport, "from_env", return_value=Mock(requests=2, get=Mock(side_effect=[NAV, page()]))
            ),
        ):
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(output.getvalue())["counts"]["turns"], 1)
        self.assertNotIn("private-test-payload", output.getvalue())
        self.assertNotIn(ASSET, output.getvalue())
