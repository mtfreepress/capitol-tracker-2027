# Private transcript reads

Tracker client 1.0.0 consumes anonymous display JSON from legislative-transcript-service. Local acceptance used service checkout `500fe0e`, OpenAPI 1.0.0 and response schema `1.0`. The contract sources are the service's `docs/openapi.json` and `docs/capitol-tracker.md`. The [reference export](reference-v1.md) runs independently in the opposite direction.

## Local acceptance

From the Tracker root, run the following with Python 3.11 or newer. The last command expects the transcript checkout with its installed `.venv/bin/meeting-media`. Supply a different checkout path if needed.

```sh
.venv/bin/python -m unittest discover -s tests/pipeline -p test_transcripts.py
.venv/bin/python scripts/package_transcripts.py
.venv/bin/python tests/integration/transcript_demo.py ../../legislative-transcript-service
```

The demo test checks the contract version and starts two successive fictional loopback servers. Each gets an ephemeral port, temporary storage and a fresh random token. It exercises the Python client and the packaged command, stops the servers and removes temporary state. No configured service credentials are needed. Run this locally with loopback access. Routine tests use synthetic objects and mocked HTTP.

## Manual command

The release is `.artifacts/private-cli/transcripts.pyz`. It contains only the client modules and entry point and uses the Python standard library. Keep it outside site publication. The private runtime must inject `TRANSCRIPT_API_BASE_URL` ending in `/v1` and `TRANSCRIPT_API_TOKEN`. Use a dedicated bearer. Keep both variables out of the site process, shell history, source control and CI. Use HTTP only for loopback in the service network namespace. Remote access requires private HTTPS with a trusted certificate. Redirects are rejected. The client never requests player URLs.

These examples use **fictional demo identifiers** with an already running demo and matching private environment.

```sh
cli=.artifacts/private-cli/transcripts.pyz
python3 -I "$cli" --smoke day 2027-01-05 --revalidate
python3 -I "$cli" --smoke meeting mtleg:standing:session-3:101
python3 -I "$cli" --smoke --limit 2 recording 00000000-1111-4444-8888-000000000001
python3 -I "$cli" --smoke bill 3 12345
python3 -I "$cli" --smoke bill 3 208
```

The same options work with `python3 -m packages.transcripts` from this checkout. Smoke output is the only CLI output mode. It reports versions, counts, requests, elapsed milliseconds and controlled error codes. Exit 0 includes successful empty discovery or explicitly unavailable links. Inspect counts for availability states. A failed request or invalid contract exits 1. `--revalidate` makes an immediate conditional GET for the same date under the same authorization. It requires a 304. A changed representation returning 200 fails this probe. Normal reads always retrieve fresh data.

## Python interface

```python
from packages.transcripts import Client

client = Client(limit=100)
meetings = client.discover("2027-01-05")
if meetings:
    meeting = client.read_meeting(meetings[0].meeting_key)
readings = client.read_bill(3, 12345)
```

- `discover` takes an America/Denver civil day. `meeting(key)` returns just the links and metadata. `read_meeting(key)` preserves all links and loads only ready recordings with revisions. A null interim session stays null.
- `read_recording(asset_uuid)` obtains current navigation and a complete pinned transcript. For streaming use `nav = client.sections(asset_uuid)` followed by `client.pages(nav)`. A page is provisional until the last cursor is null. Discard all consumed pages if iteration fails. `client.transcript(nav)` assembles only a complete result.
- `occurrences(session_id, bill_id)` requires the official numeric ID. `read_bill` returns each reading in order, preserving joint bill references. Each result keeps its occurrence with meeting key, asset, revision, section ID and context revision. Unresolved bounds leave just that navigation reference and an availability code. A changed context discards the entire bill read and retries discovery once. Withdrawal during a later reading clears earlier results for that asset within the read.
- Speaker IDs belong to one recording revision and anonymous mapping. Turn IDs belong to that asset and revision. Keep each occurrence's boundary flags separate. Start and end are full archive milliseconds, with an exclusive end. A turn starting inside a section can cross its end. Review flagged boundaries against audio. Retain the supplied timing and speech coverage metadata.
- All spoken text, display text, labels and URLs are untrusted private data. Never log, serialize to shared storage, render publicly or pass these objects into builds. Anonymous speech can still contain names. The client performs no identity joins and never starts transcription.

The transport makes one request at a time, uses a 10-second socket timeout and retries temporary transport failures or HTTP 503 twice with 200 and 400 ms backoff. It raises `TranscriptError` for failed reads. A credential failure stops the read. Drop any caller-held prior results on withdrawal or authorization failure. No durable cache, polling, summary generation or database access is involved.

## Local test report, December 31, 2026

The full Tracker suite passed 301 tests with `.venv/bin/python -m unittest discover -s tests/pipeline`. The nine isolated client tests also passed under Python 3.13 and 3.15. They cover failures midway through a read, invalid pins, cursors, unsupported responses, missing bounds, retries, withdrawals, unavailable links and sanitized output.

The deployed-form CLI produced the following local demo results. Timings are single runs in milliseconds, excluding interpreter startup.

| Check | First | After demo restart | Observed |
| --- | ---: | ---: | --- |
| Invalid token | 12.0 | 17.0 | 401, no payload |
| Day and conditional GET | 19.6 | 20.1 | One meeting, one ready recording, 304 |
| Meeting | 29.8 | 29.9 | Four sections and four turns |
| Recording, two turns per page | 30.2 | 27.8 | Same four ordered turns as unpaginated read |
| Bill ID 12345 | 26.2 | 20.9 | Two occurrences and three scoped turns |

The client also verified the null speaker, distinct original and display text, non-bill navigation, section-specific boundaries and empty results for bill ID 208. With the service stopped and credentials absent, `npm run local:build` produced 1,991 files byte-identical to the prepared baseline. Scanning found no API variable names, demo asset, meeting key or fixture text.

## Production handoff pending

Confirm host placement and the private base with the service team. Install only the archive under a dedicated user with no database, audio, review or vendor access. Keep execution manual. With a deliberately invalid test credential check 401, then use a fresh authorized credential for a date probe with revalidation. Once a ready recording is eligible, compare its meeting links, official bill IDs, navigation, revisions, timestamps, source URL, pages and full turn count. Repeat after a coordinated restart. Use isolated state for withdrawal tests. Share only status, counts, timings and versions. Roll back by disabling the command and removing its environment credentials. No public release or cleanup of a transcript database is needed.
