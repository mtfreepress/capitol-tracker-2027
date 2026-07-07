from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from packages.data.action_normalizer import (
    bill_identifier_from_state,
    load_committee_names,
    normalize_actions_for_bill,
)
from packages.data.release import canonical_json
from packages.data.vote_builder import vote_build_context
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_LEGACY = ROOT / "src" / "data"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "actions"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def build_generated_actions(
    *,
    state: Path,
    legacy: Path,
    session_id: int,
    output: Path,
) -> dict[str, Any]:
    records_root = state / "sessions" / str(session_id) / "bills" / "records"
    if not records_root.exists():
        raise FileNotFoundError(f"missing state bill records: {records_root}")
    committee_names = load_committee_names(legacy)
    vote_context = vote_build_context(state)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".generated-actions-", dir=output.parent))
    action_count = 0
    vote_count = 0
    bills = 0
    try:
        for path in sorted(records_root.glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            identifier = bill_identifier_from_state(record)
            actions = normalize_actions_for_bill(
                record,
                committee_names=committee_names,
                state=state,
                session_id=session_id,
                vote_context=vote_context,
            )
            action_count += len(actions)
            vote_count += sum(1 for action in actions if action.get("vote"))
            bills += 1
            write_json(
                temporary / f"{identifier.replace(' ', '-')}-actions.json",
                actions,
            )
        shutil.rmtree(output, ignore_errors=True)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {
        "schemaVersion": 1,
        "sessionId": session_id,
        "bills": bills,
        "actions": action_count,
        "actionsWithVotes": vote_count,
        "output": str(output),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived local action files")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    config = load_session_config(arguments.session_config)
    summary = build_generated_actions(
        state=arguments.state,
        legacy=arguments.legacy,
        session_id=config.session_id,
        output=arguments.output,
    )
    print(
        "Generated local actions: "
        f"{summary['actions']} actions for {summary['bills']} bills; "
        f"{summary['actionsWithVotes']} actions with votes"
    )
    print(f"Generated actions: {arguments.output}")


if __name__ == "__main__":
    main()
