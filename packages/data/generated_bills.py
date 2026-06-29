from __future__ import annotations

import argparse
import collections
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from packages.data.action_normalizer import bill_identifier_from_state
from packages.data.legacy.bundle.config.overrides import MANUAL_SIGNINGS, MANUAL_VETOS
from packages.data.legacy.bundle.config.procedure import BILL_STATUSES
from packages.data.progress import generate_progress, load_bill_type_steps
from packages.data.release import canonical_json
from packages.data.vote_builder import (
    district_label,
    load_legislator_lookup,
    roster_key,
    roster_lookup,
)
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_LEGACY = ROOT / "src" / "data"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "bills"
DEFAULT_REPORT = ROOT / ".artifacts" / "bill-parity.json"
DEFAULT_SUBJECT_LABELS = ROOT / "inputs" / "subjects" / "subject-labels.json"
DEFAULT_GENERATED_ACTIONS = ROOT / ".artifacts" / "generated" / "actions"

GENERATED_FIELDS = (
    "key",
    "identifier",
    "identifierLong",
    "chamber",
    "title",
    "session",
    "lcIdentifier",
    "type",
    "status",
    "progress",
    "hasBeenSentToGovernor",
    "sponsor",
    "subjects",
    "voteRequirements",
    "voteMajorityRequired",
    "lawsUrl",
)
BUDGET_BILLS = {f"HB {number}" for number in range(1, 16)}
VOTE_THRESHOLD_MAPPING = {
    "TWO_THIRDS_LEGISLATURE": "2/3 of Entire Legislature",
    "THREE_FOURTHS": "3/4 of Each House",
    "TWO_THIRDS": "2/3 of Each House",
    "SIMPLE": "Simple",
    "THREE_FIFTHS": "Three-Fifths",
}
VOTE_REQUIREMENT_PRIORITY = (
    "TWO_THIRDS_LEGISLATURE",
    "THREE_FOURTHS",
    "TWO_THIRDS",
    "SIMPLE",
    "THREE_FIFTHS",
)
STATUS_BY_KEY = {status["key"]: status for status in BILL_STATUSES}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def load_subject_labels(path: Path = DEFAULT_SUBJECT_LABELS) -> dict[str, str]:
    if not path.exists():
        return {}
    labels = read_json(path)
    return labels if isinstance(labels, dict) else {}


def bill_key(identifier: str) -> str:
    return identifier.lower().replace(" ", "-")


def display_majority(value: str) -> str:
    return VOTE_THRESHOLD_MAPPING.get(value, value.replace("_", "-").title().replace("-", " "))


def order_vote_requirements(requirements: set[str]) -> list[str]:
    return [
        requirement
        for requirement in VOTE_REQUIREMENT_PRIORITY
        if requirement in requirements
    ] + sorted(requirements - set(VOTE_REQUIREMENT_PRIORITY))


def bill_type_label(identifier: str, state_description: str | None) -> str | None:
    return state_description.lower() if state_description else None


def procedural_type(identifier: str, subjects: list[str], state_description: str | None) -> str | None:
    subject_set = set(subjects)
    if "Constitutional Amendment Proposals" in subject_set:
        return "constitutional amendment"
    if "Referendum" in subject_set:
        return "referendum"
    if "Revenue Estimating Resolution" in subject_set:
        return "revenue resolution"
    if "Legislature, Interim Studies" in subject_set or "Interim Study Resolutions" in subject_set:
        return "study resolution"
    if identifier.startswith("HR "):
        return "house resolution"
    if identifier.startswith("SR "):
        return "senate resolution"
    if identifier.startswith(("HJ ", "SJ ")):
        return "joint resolution"
    if identifier in BUDGET_BILLS:
        return "budget bill"
    return bill_type_label(identifier, state_description)


def sponsor_record(
    sponsor_id: int | None,
    *,
    legislators: dict[str, dict[str, Any]],
    roster: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    if not isinstance(sponsor_id, int):
        return None
    legislator = legislators.get(str(sponsor_id))
    if not legislator:
        return None
    first_name = legislator.get("firstName") or ""
    last_name = legislator.get("lastName") or ""
    roster_entry = roster.get(roster_key(first_name, last_name), {})
    return {
        "name": roster_entry.get("name")
        or legislator.get("name")
        or f"{first_name} {last_name}".strip(),
        "party": legislator.get("party"),
        "locale": roster_entry.get("locale"),
        "district": roster_entry.get("district") or district_label(legislator.get("district")),
    }


def subject_codes(record: dict[str, Any]) -> list[dict[str, Any]]:
    subjects = (record.get("draft") or {}).get("subjects") or []
    if not isinstance(subjects, list):
        return []
    codes = []
    for subject in subjects:
        if not isinstance(subject, dict):
            continue
        subject_code = subject.get("subjectCode")
        if isinstance(subject_code, dict):
            codes.append(subject_code)
    return codes


def bill_statuses(record: dict[str, Any]) -> list[dict[str, Any]]:
    statuses = (record.get("draft") or {}).get("billStatuses") or []
    return statuses if isinstance(statuses, list) else []


def latest_status(record: dict[str, Any]) -> dict[str, Any]:
    statuses = bill_statuses(record)
    return statuses[-1] if statuses else {}


def bill_status(record: dict[str, Any], identifier: str) -> dict[str, Any] | None:
    if identifier in MANUAL_SIGNINGS:
        return STATUS_BY_KEY.get("Became Law")
    if identifier in MANUAL_VETOS:
        return STATUS_BY_KEY.get("Probably Dead")
    status_code = latest_status(record).get("billStatusCode") or {}
    category = status_code.get("billProgressCategory") or {}
    key = category.get("description")
    return STATUS_BY_KEY.get(key)


def has_been_sent_to_governor(record: dict[str, Any]) -> bool:
    for status in bill_statuses(record):
        status_code = status.get("billStatusCode") or {}
        name = status_code.get("name")
        category = status_code.get("billProgressCategory") or {}
        if name and "Transmitted to Governor" in name:
            return True
        if category.get("description") == "Transmitted to Governor":
            return True
    return False


def action_file(actions_root: Path, identifier: str) -> Path:
    return actions_root / f"{identifier.replace(' ', '-')}-actions.json"


def load_actions(actions_root: Path, identifier: str) -> list[dict[str, Any]]:
    path = action_file(actions_root, identifier)
    if not path.exists():
        return []
    actions = read_json(path)
    return actions if isinstance(actions, list) else []


def normalize_bill_record(
    record: dict[str, Any],
    *,
    session_id: int,
    legislators: dict[str, dict[str, Any]],
    roster: dict[tuple[str, str], dict[str, Any]],
    subject_labels: dict[str, str],
    actions: list[dict[str, Any]],
    sine_die_date: date,
    bill_type_steps: dict[str, list[str]],
) -> dict[str, Any]:
    identifier = bill_identifier_from_state(record)
    bill_type = record.get("billType") or {}
    draft = record.get("draft") or {}
    subjects = subject_codes(record)
    vote_requirements = order_vote_requirements(
        {
            requirement
            for subject in subjects
            if isinstance(requirement := subject.get("voteMajorityType"), str)
        }
    )
    primary_requirement = vote_requirements[0] if vote_requirements else "SIMPLE"
    draft_number = draft.get("draftNumber")
    subject_descriptions = [
        subject_labels.get(subject["description"], subject["description"])
        for subject in subjects
        if subject.get("description")
    ]
    bill_type_value = procedural_type(identifier, subject_descriptions, bill_type.get("description"))
    chamber = (bill_type.get("chamber") or "").lower() or None
    progress = (
        generate_progress(
            identifier=identifier,
            bill_type=bill_type_value,
            first_chamber=chamber,
            actions=actions,
            sine_die_date=sine_die_date,
            bill_type_steps=bill_type_steps,
        )
        if bill_type_value and chamber
        else []
    )
    return {
        "key": bill_key(identifier),
        "identifier": identifier,
        "identifierLong": f"{bill_type.get('description')} {record.get('billNumber')}",
        "chamber": chamber,
        "title": draft.get("shortTitle"),
        "session": str(session_id),
        "lcIdentifier": draft_number,
        "type": bill_type_value,
        "status": bill_status(record, identifier),
        "progress": progress,
        "hasBeenSentToGovernor": has_been_sent_to_governor(record),
        "sponsor": sponsor_record(
            record.get("sponsorId"),
            legislators=legislators,
            roster=roster,
        ),
        "subjects": subject_descriptions,
        "voteRequirements": vote_requirements,
        "voteMajorityRequired": display_majority(primary_requirement),
        "lawsUrl": (
            f"https://bills.legmt.gov/#/laws/bill/{session_id}/{draft_number}?open_tab=sum"
            if draft_number
            else None
        ),
    }


def compare_generated_bills(
    *,
    generated: list[dict[str, Any]],
    legacy: Path,
) -> dict[str, Any]:
    legacy_bills = read_json(legacy / "bills.json")
    legacy_by_identifier = {
        bill.get("identifier"): bill
        for bill in legacy_bills
        if isinstance(bill, dict) and isinstance(bill.get("identifier"), str)
    }
    field_matches: dict[str, int] = collections.Counter()
    field_mismatches: dict[str, int] = collections.Counter()
    examples: list[dict[str, Any]] = []
    compared = 0
    missing_legacy = 0
    for bill in generated:
        identifier = bill["identifier"]
        legacy_bill = legacy_by_identifier.get(identifier)
        if not legacy_bill:
            missing_legacy += 1
            continue
        compared += 1
        for field in GENERATED_FIELDS:
            generated_value = bill.get(field)
            legacy_value = legacy_bill.get(field)
            if field == "voteRequirements" and isinstance(generated_value, list) and isinstance(legacy_value, list):
                matches = set(generated_value) == set(legacy_value)
            else:
                matches = generated_value == legacy_value
            if matches:
                field_matches[field] += 1
            else:
                field_mismatches[field] += 1
                if len(examples) < 50:
                    examples.append(
                        {
                            "bill": identifier,
                            "field": field,
                            "generated": generated_value,
                            "legacy": legacy_value,
                        }
                    )
    return {
        "schemaVersion": 1,
        "fields": list(GENERATED_FIELDS),
        "counts": {
            "generatedBills": len(generated),
            "legacyBills": len(legacy_bills),
            "billsCompared": compared,
            "missingLegacyBills": missing_legacy,
        },
        "fieldMatches": {field: field_matches[field] for field in GENERATED_FIELDS},
        "fieldMismatches": {field: field_mismatches[field] for field in GENERATED_FIELDS},
        "coverage": {
            field: (field_matches[field] / compared if compared else 0)
            for field in GENERATED_FIELDS
        },
        "examples": examples,
    }


def build_generated_bills(
    *,
    state: Path,
    legacy: Path,
    session_id: int,
    output: Path,
    report: Path,
    actions: Path = DEFAULT_GENERATED_ACTIONS,
    sine_die_date: date | None = None,
) -> dict[str, Any]:
    records_root = state / "sessions" / str(session_id) / "bills" / "records"
    if not records_root.exists():
        raise FileNotFoundError(f"missing state bill records: {records_root}")
    legislators = load_legislator_lookup(state)
    roster = roster_lookup()
    subject_labels = load_subject_labels()
    bill_type_steps = load_bill_type_steps()
    sine_die_date = sine_die_date or date.today()
    bills = [
        normalize_bill_record(
            record := read_json(path),
            session_id=session_id,
            legislators=legislators,
            roster=roster,
            subject_labels=subject_labels,
            actions=load_actions(actions, bill_identifier_from_state(record)),
            sine_die_date=sine_die_date,
            bill_type_steps=bill_type_steps,
        )
        for path in sorted(records_root.glob("*.json"))
    ]
    bills.sort(key=lambda bill: bill["identifier"])
    comparison = compare_generated_bills(generated=bills, legacy=legacy)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".generated-bills-", dir=output.parent))
    try:
        write_json(temporary / "bills.json", bills)
        shutil.rmtree(output, ignore_errors=True)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived bill collection preview")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--actions", type=Path, default=DEFAULT_GENERATED_ACTIONS)
    arguments = parser.parse_args()
    config = load_session_config(arguments.session_config)
    summary = build_generated_bills(
        state=arguments.state,
        legacy=arguments.legacy,
        session_id=config.session_id,
        output=arguments.output,
        report=arguments.report,
        actions=arguments.actions,
        sine_die_date=config.sine_die_date,
    )
    counts = summary["counts"]
    exact_fields = sum(1 for value in summary["fieldMismatches"].values() if value == 0)
    print(
        "Generated bill preview: "
        f"{counts['generatedBills']} bills; "
        f"{exact_fields}/{len(GENERATED_FIELDS)} fields match legacy exactly"
    )
    print(f"Bill parity report: {arguments.report}")


if __name__ == "__main__":
    main()
