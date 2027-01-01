"""Operational counts only, including on error."""

import argparse
import json
from collections import Counter
from time import monotonic

from . import Client, TranscriptError
from .models import CLIENT_VERSION, CONTRACT_VERSION


def smoke(client, args):
    counts = Counter()

    def add(result):
        counts["recordings"] += 1
        counts["sections"] += len(result.navigation.sections)
        counts["turns"] += len(result.transcript.turns)

    if args.command == "day":
        meetings = client.discover(args.day, revalidate=args.revalidate)
        counts["meetings"] = len(meetings)
        counts["recordings"] = sum(len(m.recordings) for m in meetings)
        counts.update(r.state for m in meetings for r in m.recordings)
        if args.revalidate:
            counts["http_304"] = 1
    elif args.command == "meeting":
        result = client.read_meeting(args.key)
        counts["meetings"] = 1
        for link in result.recordings:
            if link.result:
                add(link.result)
            else:
                counts["recordings"] += 1
                counts[link.unavailable] += 1
    elif args.command == "recording":
        add(client.read_recording(args.asset))
    else:
        results = client.read_bill(args.session, args.bill)
        counts["occurrences"] = len(results)
        for result in results:
            if result.transcript:
                counts["turns"] += len(result.transcript.turns)
            else:
                counts[result.unavailable] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument(
        "--smoke", action="store_true", help="Report counts and timing (default and only output)"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    day = commands.add_parser("day")
    day.add_argument("day")
    day.add_argument(
        "--revalidate", action="store_true", help="Require an immediate conditional GET to return 304"
    )
    commands.add_parser("meeting").add_argument("key")
    commands.add_parser("recording").add_argument("asset")
    bill = commands.add_parser("bill")
    bill.add_argument("session", type=int)
    bill.add_argument("bill", type=int)
    args = parser.parse_args()
    start = monotonic()
    client = None
    report = {"client": CLIENT_VERSION, "contract": CONTRACT_VERSION}
    try:
        client = Client(limit=args.limit)
        report.update(status="ok", counts=smoke(client, args))
    except TranscriptError as error:
        report.update(status="error", error=error.code, http_status=error.status)
    except Exception:  # noqa: BLE001
        # No tracebacks, exception bodies, request headers or private data on stderr.
        report.update(status="error", error="internal_error")
    report.update(
        requests=client.transport.requests if client else 0, elapsed_ms=round((monotonic() - start) * 1000, 1)
    )
    print(json.dumps(report))
    return int(report["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())
