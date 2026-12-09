from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "src" / "data"
DEFAULT_PUBLIC = ROOT / "public"

REQUIRED_JSON_FILES = (
    "bills.json",
    "lawmakers.json",
    "committees.json",
    "calendar.json",
    "header.json",
)
OPTIONAL_JSON_FILES = (
    "articles.json",
    "bill-categories.json",
    "contact.json",
    "governor.json",
    "house.json",
    "participation.json",
    "process-annotations.json",
    "senate.json",
)
REQUIRED_BILL_FIELDS = ("key", "identifier", "title", "type", "status", "progress")
REQUIRED_LAWMAKER_FIELDS = ("key", "name", "party", "chamber", "district")
REQUIRED_COMMITTEE_FIELDS = ("key", "name", "chamber", "bills")
REQUIRED_CALENDAR_FIELDS = ("dates", "dateMap")
DOCUMENT_INDEX_TYPES = ("bill-texts", "amendments", "fiscal-notes", "legal-notes", "veto-letters")


def read_json(path: Path, errors: list[str]) -> Any | None:
    if not path.exists():
        errors.append(f"missing JSON file: {path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        errors.append(f"invalid JSON in {path}: {error}")
        return None


def require_fields(
    record: dict[str, Any],
    fields: tuple[str, ...],
    *,
    label: str,
    errors: list[str],
) -> None:
    missing = [field for field in fields if field not in record]
    if missing:
        errors.append(f"{label} missing fields: {missing}")


def validate_collection(
    value: Any,
    *,
    name: str,
    required_fields: tuple[str, ...],
    errors: list[str],
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        errors.append(f"{name} must be an array")
        return []
    if not value:
        errors.append(f"{name} must not be empty")
        return []

    records: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"{name}[{index}] must be an object")
            continue
        records.append(item)
        label = f"{name}[{index}]"
        require_fields(item, required_fields, label=label, errors=errors)
        key = item.get("key")
        if isinstance(key, str):
            if key in seen_keys:
                errors.append(f"{name} contains duplicate key: {key}")
            seen_keys.add(key)
    return records


def action_file(source: Path, identifier: str) -> Path:
    return source / "bills" / f"{identifier.replace(' ', '-')}-actions.json"


def validate_bill_actions(source: Path, bills: list[dict[str, Any]], errors: list[str]) -> None:
    missing: list[str] = []
    invalid: list[str] = []
    for bill in bills:
        identifier = bill.get("identifier")
        if not isinstance(identifier, str):
            continue
        path = action_file(source, identifier)
        if not path.exists():
            missing.append(identifier)
            continue
        actions = read_json(path, errors)
        if actions is not None and not isinstance(actions, list):
            invalid.append(identifier)

    if missing:
        preview = ", ".join(missing[:10])
        suffix = "" if len(missing) <= 10 else f", and {len(missing) - 10} more"
        errors.append(f"missing bill action files for {preview}{suffix}")
    if invalid:
        preview = ", ".join(invalid[:10])
        suffix = "" if len(invalid) <= 10 else f", and {len(invalid) - 10} more"
        errors.append(f"bill action files must contain arrays for {preview}{suffix}")


def validate_calendar(value: Any, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append("calendar.json must be an object")
        return
    require_fields(
        value,
        REQUIRED_CALENDAR_FIELDS,
        label="calendar.json",
        errors=errors,
    )
    dates = value.get("dates")
    date_map = value.get("dateMap")
    if not isinstance(dates, list):
        errors.append("calendar.json dates must be an array")
        return
    if not isinstance(date_map, dict):
        errors.append("calendar.json dateMap must be an object")
        return
    date_keys = {day.get("key") for day in dates if isinstance(day, dict)}
    missing = sorted(key for key in date_keys if isinstance(key, str) and key not in date_map)
    if missing:
        errors.append(f"calendar dateMap missing date keys: {missing[:10]}")


def validate_public_documents(public: Path, errors: list[str]) -> None:
    document_index = read_json(public / "document-index.json", errors)
    if isinstance(document_index, dict):
        missing_types = [
            document_type
            for document_type in DOCUMENT_INDEX_TYPES
            if document_type not in document_index
        ]
        if missing_types:
            errors.append(f"document-index.json missing keys: {missing_types}")
        for document_type in DOCUMENT_INDEX_TYPES:
            if document_type in document_index and not isinstance(document_index[document_type], dict):
                errors.append(f"document-index.json {document_type} must be an object")

    amendments = public / "bills-with-amendments.txt"
    if not amendments.exists():
        errors.append(f"missing file: {amendments}")


def validate_normalized_inputs(source: Path, public: Path) -> list[str]:
    errors: list[str] = []
    loaded: dict[str, Any] = {}

    for name in REQUIRED_JSON_FILES:
        loaded[name] = read_json(source / name, errors)
    for name in OPTIONAL_JSON_FILES:
        path = source / name
        if path.exists():
            read_json(path, errors)

    bills = validate_collection(
        loaded.get("bills.json"),
        name="bills.json",
        required_fields=REQUIRED_BILL_FIELDS,
        errors=errors,
    )
    validate_collection(
        loaded.get("lawmakers.json"),
        name="lawmakers.json",
        required_fields=REQUIRED_LAWMAKER_FIELDS,
        errors=errors,
    )
    validate_collection(
        loaded.get("committees.json"),
        name="committees.json",
        required_fields=REQUIRED_COMMITTEE_FIELDS,
        errors=errors,
    )
    validate_calendar(loaded.get("calendar.json"), errors)
    validate_bill_actions(source, bills, errors)
    validate_public_documents(public, errors)

    header = loaded.get("header.json")
    if isinstance(header, dict) and "updateTime" not in header:
        errors.append("header.json missing updateTime")
    elif header is not None and not isinstance(header, dict):
        errors.append("header.json must be an object")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate normalized Capitol Tracker UI inputs")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--public", type=Path, default=DEFAULT_PUBLIC)
    arguments = parser.parse_args()

    errors = validate_normalized_inputs(arguments.source, arguments.public)
    if errors:
        for error in errors[:100]:
            print(f"ERROR: {error}")
        if len(errors) > 100:
            print(f"...and {len(errors) - 100} more errors")
        raise SystemExit(1)
    print("Normalized input validation passed")


if __name__ == "__main__":
    main()
