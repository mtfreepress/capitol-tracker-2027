from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from packages.interface.montana import MontanaLegislatureClient
from packages.interface.session import DEFAULT_SESSION_CONFIG, SessionConfig, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_PARITY_SOURCE = ROOT / "src" / "data" / "bills.json"


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8") + b"\n"


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(canonical_json(value))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def bill_identifier(bill: dict[str, Any]) -> str | None:
    bill_type = (bill.get("billType") or {}).get("code")
    bill_number = bill.get("billNumber")
    if not bill_type or bill_number is None:
        return None
    return f"{bill_type.upper()} {bill_number}"


def bill_list_record(bill: dict[str, Any]) -> dict[str, Any] | None:
    identifier = bill_identifier(bill)
    if identifier is None:
        return None
    bill_type, bill_number = identifier.split(" ", 1)
    return {
        "lc": (bill.get("draft") or {}).get("draftNumber"),
        "id": bill.get("id"),
        "billType": bill_type,
        "billNumber": int(bill_number),
    }


def validate_bills_response(response: Any) -> list[dict[str, Any]]:
    if not isinstance(response, dict):
        raise ValueError("bill response must be an object")
    bills = response.get("content")
    if not isinstance(bills, list):
        raise ValueError("bill response content must be an array")
    if response.get("totalElements") is not None and response["totalElements"] != len(bills):
        raise ValueError(
            f"bill response is incomplete: expected {response['totalElements']}, received {len(bills)}"
        )
    return bills


def site_bill_identifiers(path: Path) -> set[str]:
    bills = json.loads(path.read_text(encoding="utf-8"))
    return {
        identifier
        for bill in bills
        if (identifier := bill.get("identifier") or bill.get("key"))
    }


def write_bill_snapshot(
    response: dict[str, Any],
    config: SessionConfig,
    state_root: Path,
) -> dict[str, Any]:
    bills = validate_bills_response(response)
    session_parent = state_root / "sessions" / str(config.session_id)
    session_parent.mkdir(parents=True, exist_ok=True)
    session_root = session_parent / "bills"
    temporary_root = Path(tempfile.mkdtemp(prefix=".bills-", dir=session_parent))
    records_root = temporary_root / "records"
    records_root.mkdir(parents=True, exist_ok=True)

    try:
        bill_list = []
        for bill in bills:
            record = bill_list_record(bill)
            if record is None:
                continue
            bill_list.append(record)
            atomic_write_json(
                records_root / f"{record['billType']}-{record['billNumber']}.json",
                bill,
            )

        bill_list.sort(key=lambda item: (item["billType"], item["billNumber"]))
        atomic_write_json(temporary_root / "raw.json", response)
        atomic_write_json(temporary_root / "list.json", bill_list)
        shutil.rmtree(session_root, ignore_errors=True)
        os.replace(temporary_root, session_root)
    except Exception:
        shutil.rmtree(temporary_root, ignore_errors=True)
        raise

    return {
        "apiRecords": len(bills),
        "listedBills": len(bill_list),
        "sessionRoot": str(session_root),
    }


def acquire_bills(
    config: SessionConfig,
    state_root: Path = DEFAULT_STATE,
    parity_source: Path | None = DEFAULT_PARITY_SOURCE,
) -> dict[str, Any]:
    client = MontanaLegislatureClient(state_root / "http")
    response, changed = client.fetch_bills(config.session_id)
    summary = write_bill_snapshot(response, config, state_root)
    summary["sourceChanged"] = changed

    if parity_source is not None:
        acquired = {
            f"{record['billType']} {record['billNumber']}"
            for record in json.loads(
                (
                    state_root
                    / "sessions"
                    / str(config.session_id)
                    / "bills"
                    / "list.json"
                ).read_text(encoding="utf-8")
            )
        }
        expected = site_bill_identifiers(parity_source)
        missing = sorted(expected - acquired)
        extra = sorted(acquired - expected)
        if missing or extra:
            raise ValueError(
                "bill acquisition parity failed: "
                f"{len(missing)} missing, {len(extra)} extra"
            )
        summary["parityBills"] = len(expected)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquire Montana Legislature source data")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--session-id", type=int, help="Override the source session for isolated bill acquisition only")
    parser.add_argument("--parity-source", type=Path, default=DEFAULT_PARITY_SOURCE)
    parser.add_argument(
        "--no-parity",
        action="store_true",
        help="Do not compare acquired bill identifiers with the current site data",
    )
    arguments = parser.parse_args()

    config = load_session_config(arguments.session_config)
    if arguments.session_id is not None:
        if arguments.session_id < 1:
            parser.error("--session-id must be positive")
        config = replace(config, session_id=arguments.session_id)
    summary = acquire_bills(
        config,
        arguments.state,
        None if arguments.no_parity else arguments.parity_source,
    )
    changed = "changed" if summary["sourceChanged"] else "unchanged"
    print(
        f"Acquired {summary['apiRecords']} API records; "
        f"{summary['listedBills']} numbered bills ({changed})"
    )
    if "parityBills" in summary:
        print(f"Bill identifier parity passed: {summary['parityBills']} bills")
    print(f"Source state: {summary['sessionRoot']}")


if __name__ == "__main__":
    main()
