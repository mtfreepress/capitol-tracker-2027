"""Build the UI timestamp from persisted source provenance, without wall-clock churn."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from packages.data.release import write_json
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]


def build_header(state: Path, session_id: int) -> dict[str, str]:
    index = {}
    for path in sorted((state / "http").rglob("index.json")):
        index.update(json.loads(path.read_text(encoding="utf-8")))
    timestamps = []
    for key, record in index.items():
        if key == "legislators/list" or key.startswith(f"sessions/{session_id}/"):
            timestamp = datetime.fromisoformat(record.get("changed_at") or record["fetched_at"])
            if timestamp.tzinfo is None:
                raise ValueError(f"Source timestamp lacks a timezone: {key}")
            timestamps.append(timestamp)
    if not timestamps:
        raise ValueError(f"No source acquisition provenance for session {session_id}")
    return {"updateTime": max(timestamps).astimezone(timezone.utc).isoformat()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=ROOT / "packages/interface/state")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=ROOT / ".artifacts/generated/pages/header.json")
    arguments = parser.parse_args()
    write_json(arguments.output, build_header(arguments.state, load_session_config(arguments.session_config).session_id))


if __name__ == "__main__":
    main()
