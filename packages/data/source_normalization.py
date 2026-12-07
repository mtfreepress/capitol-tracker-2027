"""Block canonical generation when upstream status vocabulary changes."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from packages.data.action_normalizer import ACTION_FLAGS_BY_DESCRIPTION, clean_status_name
from packages.data.generated_bills import STATUS_BY_KEY
from packages.data.source_status import UnknownSourceStatus, action_name, bill_status_key, category_name
from packages.interface.acquire import DEFAULT_STATE
from packages.interface.session import load_session_config

ROOT = Path(__file__).resolve().parents[2]


def review(state: Path, session_id: int) -> dict:
    records = sorted((state / "sessions" / str(session_id) / "bills/records").glob("*.json"))
    if not records:
        raise ValueError("No source bill records to review")
    categories, descriptions = Counter(), Counter()
    examples = []
    for path in records:
        record = json.loads(path.read_bytes())
        statuses = (record.get("draft") or {}).get("billStatuses") or []
        for status in statuses:
            _, description = clean_status_name((status.get("billStatusCode") or {}).get("name") or "")
            try:
                _, normalized = clean_status_name(action_name(status))
                recognized = normalized in ACTION_FLAGS_BY_DESCRIPTION
            except UnknownSourceStatus:
                recognized = False
            if not recognized:
                descriptions[description] += 1
                if len(examples) < 20:
                    examples.append({"bill": path.stem, "statusId": status.get("id"),
                                     "description": description, "result": status.get("result")})
        if statuses:
            category = category_name(statuses[-1])
            try:
                recognized = bill_status_key(record) in STATUS_BY_KEY
            except UnknownSourceStatus:
                recognized = False
            if not recognized:
                categories[str(category)] += 1
    return {"status": "failed" if categories or descriptions else "succeeded", "bills": len(records),
            "unmappedBillStatusCategories": dict(categories), "unmappedActionDescriptions": dict(descriptions),
            "examples": examples}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--session-id", type=int, help="Override source session for isolated vocabulary review")
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/source-normalization-report.json")
    args = parser.parse_args()
    session_id = args.session_id if args.session_id is not None else load_session_config().session_id
    if session_id < 1:
        parser.error("--session-id must be positive")
    report = review(args.state, session_id)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if report["status"] != "succeeded":
        raise SystemExit(f"Unmapped source status vocabulary; canonical generation blocked. Review {args.report}")
    print(f"Source normalization vocabulary recognized for {report['bills']} bills")


if __name__ == "__main__":
    main()
