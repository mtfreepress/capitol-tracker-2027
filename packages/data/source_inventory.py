from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_LEGACY = ROOT / "src" / "data"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "source-coverage.json"
DOCUMENT_TYPES = (
    "bill-texts",
    "amendments",
    "fiscal-notes",
    "legal-notes",
    "veto-letters",
)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def state_bill_identifier(record: dict[str, Any]) -> str:
    return f"{record['billType']} {record['billNumber']}"


def file_bill_identifier(path: Path) -> str:
    return path.stem.replace("-actions", "").replace("-", " ")


def action_path(legacy: Path, identifier: str) -> Path:
    return legacy / "bills" / f"{identifier.replace(' ', '-')}-actions.json"


def bill_status_count(record: dict[str, Any]) -> int:
    statuses = (record.get("draft") or {}).get("billStatuses")
    return len(statuses) if isinstance(statuses, list) else 0


def build_source_inventory(
    *,
    state: Path,
    legacy: Path,
    session_id: int,
) -> dict[str, Any]:
    session_root = state / "sessions" / str(session_id)
    bill_list_path = session_root / "bills" / "list.json"
    if not bill_list_path.exists():
        raise FileNotFoundError(f"missing acquired bill list: {bill_list_path}")

    state_bill_list = read_json(bill_list_path)
    if not isinstance(state_bill_list, list):
        raise ValueError(f"{bill_list_path} must contain an array")

    state_identifiers = {state_bill_identifier(record) for record in state_bill_list}
    legacy_bills = read_json(legacy / "bills.json")
    if not isinstance(legacy_bills, list):
        raise ValueError(f"{legacy / 'bills.json'} must contain an array")
    legacy_identifiers = {
        bill["identifier"]
        for bill in legacy_bills
        if isinstance(bill, dict) and isinstance(bill.get("identifier"), str)
    }

    action_files = sorted((legacy / "bills").glob("*-actions.json"))
    action_identifiers = {file_bill_identifier(path) for path in action_files}

    records_root = session_root / "bills" / "records"
    state_records = sorted(records_root.glob("*.json"))
    status_counts = {}
    for path in state_records:
        identifier = path.stem.replace("-", " ")
        status_counts[identifier] = bill_status_count(read_json(path))

    document_metadata = {}
    for document_type in DOCUMENT_TYPES:
        root = session_root / "documents" / "metadata" / document_type
        document_metadata[document_type] = len(list(root.glob("*.json"))) if root.exists() else 0

    missing_action_files = sorted(legacy_identifiers - action_identifiers)
    matched_identifiers = state_identifiers & legacy_identifiers
    local_status_candidates = {
        identifier
        for identifier in matched_identifiers
        if status_counts.get(identifier, 0) > 0
    }

    return {
        "schemaVersion": 1,
        "sessionId": session_id,
        "counts": {
            "stateBills": len(state_identifiers),
            "stateRecords": len(state_records),
            "legacyBills": len(legacy_identifiers),
            "matchedBills": len(matched_identifiers),
            "legacyActionFiles": len(action_identifiers),
            "missingLegacyActionFiles": len(missing_action_files),
            "stateBillsMissingFromLegacy": len(state_identifiers - legacy_identifiers),
            "legacyBillsMissingFromState": len(legacy_identifiers - state_identifiers),
            "matchedBillsWithStateStatuses": len(local_status_candidates),
        },
        "documentMetadata": document_metadata,
        "missing": {
            "legacyActionFiles": missing_action_files[:100],
            "stateBillsMissingFromLegacy": sorted(state_identifiers - legacy_identifiers)[:100],
            "legacyBillsMissingFromState": sorted(legacy_identifiers - state_identifiers)[:100],
        },
        "coverage": {
            "billIdentity": (
                len(matched_identifiers) / len(legacy_identifiers)
                if legacy_identifiers
                else 0
            ),
            "legacyActions": (
                (len(legacy_identifiers) - len(missing_action_files)) / len(legacy_identifiers)
                if legacy_identifiers
                else 0
            ),
            "stateStatusCandidates": (
                len(local_status_candidates) / len(legacy_identifiers)
                if legacy_identifiers
                else 0
            ),
        },
    }


def write_inventory(path: Path, inventory: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(inventory, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Report how much legacy UI data can be traced to local acquired state"
    )
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    config = load_session_config(arguments.session_config)
    inventory = build_source_inventory(
        state=arguments.state,
        legacy=arguments.legacy,
        session_id=config.session_id,
    )
    write_inventory(arguments.output, inventory)
    counts = inventory["counts"]
    print(
        "Source coverage: "
        f"{counts['matchedBills']}/{counts['legacyBills']} legacy bills matched to acquired state; "
        f"{counts['missingLegacyActionFiles']} missing action files"
    )
    print(f"Source coverage report: {arguments.output}")


if __name__ == "__main__":
    main()
