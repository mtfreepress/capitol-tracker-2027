from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - exercised when PyYAML is not installed.
    yaml = None

from packages.data.action_normalizer import bill_identifier_from_state
from packages.data.source_status import bill_status_key
from packages.data.rules import LAWMAKER_NAME_CLEANING
from packages.data.rules import MANUAL_SIGNINGS, MANUAL_VETOS
from packages.data.rules import BILL_STATUSES
from packages.data.progress import generate_progress, load_bill_type_steps
from packages.data.release import canonical_json
from packages.data.vote_builder import (
    district_label,
    load_legislator_lookup,
    roster_key,
    roster_lookup,
)
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config, configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "packages" / "interface" / "state"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "bills"
DEFAULT_REPORT = ROOT / ".artifacts" / "bill-parity.json"
DEFAULT_SUBJECT_LABELS = ROOT / "inputs" / "subjects" / "subject-labels.json"
DEFAULT_GENERATED_ACTIONS = ROOT / ".artifacts" / "generated" / "actions"
DEFAULT_BILL_ANNOTATIONS = configured_input("billAnnotations", default=ROOT / "inputs/annotations/bills")
DEFAULT_ARTICLES = configured_input("articles", default=ROOT / "inputs/coverage/articles.json")
DEFAULT_DOCUMENTS = ROOT / ".documents"
DEFAULT_GENERATED_CALENDAR = ROOT / ".artifacts" / "generated" / "calendar" / "calendar.json"
LOCAL_TIMEZONE = ZoneInfo("America/Denver")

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
    "requestor",
    "subjects",
    "tags",
    "isMajorBill",
    "majorBillCategory",
    "explanation",
    "billPageText",
    "articles",
    "numArticles",
    "vetoMemoUrl",
    "vetoPollUrl",
    "vetoProgress",
    "voteRequirements",
    "voteMajorityRequired",
    "lawsUrl",
    "deadlineCategory",
    "transmittalDeadline",
    "secondHouseReturnIfAmendedDeadline",
    "textUrl",
    "fiscalNoteUrl",
    "amendmentsUrl",
    "legalNoteUrl",
    "isOnCalendar",
)
EMPTY_LIST_EQUIVALENT_FIELDS = {"vetoProgress"}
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


def parse_scalar_yaml_value(value: str) -> Any:
    value = value.strip()
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if value.lower() in ("null", "none", "~"):
        return None
    return value.strip("'\"")


def read_simple_yaml_mapping(path: Path) -> dict[str, Any]:
    """Parse the simple annotation YAML files without requiring PyYAML.

    The checked-in bill annotations currently use top-level scalar keys and
    literal block strings. If annotations become more complex, installing
    PyYAML remains supported and will take precedence.
    """

    data: dict[str, Any] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped == "---" or stripped.startswith("#"):
            index += 1
            continue
        if ":" not in line:
            index += 1
            continue
        key, raw_value = line.split(":", 1)
        key = key.strip()
        raw_value = raw_value.strip()
        if raw_value == "|":
            index += 1
            block: list[str] = []
            while index < len(lines):
                block_line = lines[index]
                if block_line and not block_line.startswith((" ", "\t")):
                    break
                block.append(block_line[2:] if block_line.startswith("  ") else block_line.lstrip())
                index += 1
            data[key] = "\n".join(block) + ("\n" if block else "")
            continue
        data[key] = parse_scalar_yaml_value(raw_value)
        index += 1
    return data


def read_yaml(path: Path) -> Any:
    if yaml is not None:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    return read_simple_yaml_mapping(path)


def load_subject_labels(path: Path = DEFAULT_SUBJECT_LABELS) -> dict[str, str]:
    if not path.exists():
        return {}
    labels = read_json(path)
    return labels if isinstance(labels, dict) else {}


def bill_key(identifier: str) -> str:
    return identifier.lower().replace(" ", "-")


def normalized_bill_identifier(identifier: str | None) -> str:
    return "".join(character for character in (identifier or "").lower() if character.isalnum())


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


def requestor_name(record: dict[str, Any], sponsor: dict[str, Any] | None, references: dict | None = None) -> str | None:
    """Return the best available requester label from local state data.

    The current state bill records do not expose the old interface's requester
    object. If a future endpoint adds it, prefer that explicit value; otherwise
    fall back to the sponsor name so the UI keeps rendering a requester label
    without depending on legacy tracker data.
    """

    for key in ("requestor", "requester", "billRequestor", "draftRequestor"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            for name_key in ("name", "description", "displayName"):
                name = value.get(name_key)
                if isinstance(name, str) and name.strip():
                    return name.strip()
    draft = record.get("draft") or {}
    if references is not None and draft.get("requesterType") and draft.get("requesterId") is not None:
        return references.get("requesters", {}).get(draft["requesterType"], {}).get(str(draft["requesterId"]))
    if sponsor and isinstance(sponsor.get("name"), str):
        return sponsor["name"]
    return None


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
    key = bill_status_key(record)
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


def load_bill_annotations(path: Path = DEFAULT_BILL_ANNOTATIONS) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    annotations: dict[str, dict[str, Any]] = {}
    for annotation_path in sorted(path.glob("*.yml")):
        annotation = read_yaml(annotation_path)
        if not isinstance(annotation, dict):
            continue
        key = normalized_bill_identifier(annotation.get("identifier"))
        if key:
            annotations[key] = annotation
    return annotations


def annotation_for_bill(
    identifier: str,
    annotations: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return annotations.get(normalized_bill_identifier(identifier), {})


def tag_names(annotation: dict[str, Any]) -> list[str]:
    tags = annotation.get("tags") or []
    if not isinstance(tags, list):
        return []
    names: list[str] = []
    for tag in tags:
        if isinstance(tag, dict) and isinstance(tag.get("name"), str):
            names.append(tag["name"])
        elif isinstance(tag, str):
            names.append(tag)
    return names


def clean_bill_article_tag(tag: str) -> str:
    replacements = (
        ("House Joint Resolution ", "HJ R "),
        ("Senate Joint Resolution ", "SJ R "),
        ("House Bill ", "HB "),
        ("Senate Bill ", "SB "),
    )
    for long, short in replacements:
        if tag.startswith(long):
            return short + tag[len(long):]

    if re.match(r"^(HB|SB|HJ R|SJ R) ", tag):
        for long, short in replacements:
            tag = tag.replace(f" {long}", f" {short}")
    return tag


def is_bill_article_tag(tag: str) -> bool:
    import re

    return bool(re.search(r"(House|Senate|Joint) (Bill|Resolution) [0-9]{1,4}", tag))


def is_governor_article_tag(tag: str) -> bool:
    import re

    return bool(re.search(r"(Greg Gianforte|Steve Bullock)", tag))


def article_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LOCAL_TIMEZONE)
    parsed = parsed.astimezone(UTC)
    return parsed.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def lawmaker_names(roster: dict[tuple[str, str], dict[str, Any]]) -> set[str]:
    return {
        name
        for entry in roster.values()
        if isinstance(name := entry.get("name"), str)
    } | set(LAWMAKER_NAME_CLEANING.values())


def normalize_article(
    article: dict[str, Any],
    *,
    lawmaker_name_set: set[str],
) -> dict[str, Any]:
    tags = article.get("tags") or []
    tags = tags if isinstance(tags, list) else []
    categories = article.get("categories") or []
    categories = categories if isinstance(categories, list) else []
    return {
        "title": article.get("title"),
        "category": categories[0] if categories else None,
        "subtitle": "",
        "date": article_date(article.get("date")),
        "link": article.get("link"),
        "author": article.get("author"),
        "imageUrl": article.get("featuredImage"),
        "billTags": [
            clean_bill_article_tag(tag)
            for tag in tags
            if isinstance(tag, str) and is_bill_article_tag(tag)
        ],
        "lawmakerTags": [
            tag
            for tag in tags
            if isinstance(tag, str) and tag in lawmaker_name_set
        ],
        "governorTags": [
            tag
            for tag in tags
            if isinstance(tag, str) and is_governor_article_tag(tag)
        ],
    }


def load_articles_by_bill(
    path: Path = DEFAULT_ARTICLES,
    *,
    roster: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    if not path.exists():
        return {}
    articles = read_json(path)
    if not isinstance(articles, list):
        return {}
    by_bill: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    lawmaker_name_set = lawmaker_names(roster)
    for raw_article in articles:
        if not isinstance(raw_article, dict):
            continue
        article = normalize_article(raw_article, lawmaker_name_set=lawmaker_name_set)
        for tag in article["billTags"]:
            by_bill[tag].append(article)
    return dict(by_bill)


def load_veto_document_urls(documents: Path = DEFAULT_DOCUMENTS) -> dict[str, dict[str, str | None]]:
    root = documents / "veto-letters"
    if not root.exists():
        return {}
    urls: dict[str, dict[str, str | None]] = {}
    for bill_dir in sorted(path for path in root.iterdir() if path.is_dir()):
        files = sorted(path for path in bill_dir.iterdir() if path.is_file())
        governor_veto = next((path for path in files if "GovVeto" in path.name), None)
        veto_poll = next((path for path in files if "Veto-Poll" in path.name), None)
        if not governor_veto and not veto_poll:
            continue
        urls[bill_dir.name.replace("-", " ")] = {
            "vetoMemoUrl": (
                f"/veto-letters/{bill_dir.name}/{quote(governor_veto.name)}"
                if governor_veto
                else None
            ),
            "vetoPollUrl": (
                f"/veto-letters/{bill_dir.name}/{quote(veto_poll.name)}"
                if veto_poll
                else None
            ),
        }
    return urls


def document_url(kind: str, bill_key: str, filename: str) -> str:
    return f"/{kind}/{bill_key}/{quote(filename)}"


def first_pdf_url(documents: Path, kind: str, identifier: str) -> str | None:
    bill_key = identifier.replace(" ", "-")
    bill_dir = documents / kind / bill_key
    if not bill_dir.exists():
        return None
    files = sorted(path for path in bill_dir.iterdir() if path.is_file() and path.suffix.lower() == ".pdf")
    if not files:
        return None
    stable_alias = bill_dir / f"{bill_key}.pdf"
    chosen = stable_alias if stable_alias.exists() else files[0]
    return document_url(kind, bill_key, chosen.name)


def load_document_urls(documents: Path = DEFAULT_DOCUMENTS) -> dict[str, dict[str, str | None]]:
    bill_texts_root = documents / "bill-texts"
    bill_keys = set()
    if bill_texts_root.exists():
        bill_keys.update(path.name for path in bill_texts_root.iterdir() if path.is_dir())
    for kind in ("fiscal-notes", "legal-notes", "amendments"):
        root = documents / kind
        if root.exists():
            bill_keys.update(path.name for path in root.iterdir() if path.is_dir())

    urls: dict[str, dict[str, str | None]] = {}
    for bill_key in sorted(bill_keys):
        identifier = bill_key.replace("-", " ")
        urls[identifier] = {
            "textUrl": first_pdf_url(documents, "bill-texts", identifier),
            "fiscalNoteUrl": first_pdf_url(documents, "fiscal-notes", identifier),
            "legalNoteUrl": first_pdf_url(documents, "legal-notes", identifier),
            "amendmentsUrl": first_pdf_url(documents, "amendments", identifier),
        }
    return urls


def load_bills_on_calendar(path: Path = DEFAULT_GENERATED_CALENDAR) -> set[str]:
    if not path.exists():
        return set()
    calendar = read_json(path)
    bills = calendar.get("billsOnCalendar") if isinstance(calendar, dict) else None
    return {bill for bill in bills if isinstance(bill, str)} if isinstance(bills, list) else set()


def action_with_flag(actions: list[dict[str, Any]], flag: str) -> dict[str, Any] | None:
    return next((action for action in actions if action.get(flag)), None)


def build_veto_progress(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    veto_action = action_with_flag(actions, "vetoed")
    poll_action = action_with_flag(actions, "vetoOverridePending")
    failed_action = action_with_flag(actions, "vetoOverrideFailed")
    overridden_action = action_with_flag(actions, "vetoOverridden")
    if not any((veto_action, poll_action, failed_action, overridden_action)):
        return []

    steps: list[dict[str, Any]] = []
    if veto_action:
        steps.append(
            {
                "step": "governor veto",
                "status": "blocked",
                "statusLabel": "Governor veto",
                "statusDate": veto_action.get("date"),
            }
        )
    if poll_action:
        steps.append(
            {
                "step": "veto override poll",
                "status": "current" if not (failed_action or overridden_action) else "passed",
                "statusLabel": "Override poll sent",
                "statusDate": poll_action.get("date"),
            }
        )
    if failed_action or overridden_action:
        outcome = overridden_action or failed_action
        steps.append(
            {
                "step": "veto override outcome",
                "status": "passed" if overridden_action else "blocked",
                "statusLabel": "Override passed" if overridden_action else "Override failed",
                "statusDate": outcome.get("date") if outcome else None,
            }
        )
    return steps


def normalize_bill_record(
    record: dict[str, Any],
    *,
    session_id: int,
    legislators: dict[str, dict[str, Any]],
    roster: dict[tuple[str, str], dict[str, Any]],
    subject_labels: dict[str, str],
    actions: list[dict[str, Any]],
    sine_die_date: date | None,
    bill_type_steps: dict[str, list[str]],
    annotations: dict[str, dict[str, Any]],
    articles_by_bill: dict[str, list[dict[str, Any]]],
    veto_document_urls: dict[str, dict[str, str | None]],
    document_urls: dict[str, dict[str, str | None]],
    bills_on_calendar: set[str],
    references: dict | None = None,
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
    annotation = annotation_for_bill(identifier, annotations)
    articles = articles_by_bill.get(identifier, [])
    veto_documents = veto_document_urls.get(identifier, {})
    local_documents = document_urls.get(identifier, {})
    veto_memo_url = annotation.get("vetoMemoUrl") or veto_documents.get("vetoMemoUrl")
    veto_poll_url = veto_documents.get("vetoPollUrl")
    sponsor = sponsor_record(
        record.get("sponsorId"),
        legislators=legislators,
        roster=roster,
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
        "sponsor": sponsor,
        "requestor": requestor_name(record, sponsor, references),
        "subjects": subject_descriptions,
        "tags": tag_names(annotation),
        "isMajorBill": annotation.get("isKeyBill"),
        "majorBillCategory": annotation.get("category") or annotation.get("billCategory"),
        "explanation": annotation.get("Explanation") or annotation.get("explanation"),
        "billPageText": annotation.get("billPageText"),
        "articles": articles,
        "numArticles": len(articles),
        "vetoMemoUrl": veto_memo_url,
        "vetoPollUrl": veto_poll_url,
        "vetoProgress": build_veto_progress(actions),
        "voteRequirements": vote_requirements,
        "voteMajorityRequired": display_majority(primary_requirement),
        "lawsUrl": (
            f"https://bills.legmt.gov/#/laws/bill/{session_id}/{draft_number}?open_tab=sum"
            if draft_number
            else None
        ),
        **({key: (references.get("deadlines", {}).get(str(record.get("deadlineCodeId"))) or {}).get(key)
             for key in ("deadlineCategory", "transmittalDeadline", "secondHouseReturnIfAmendedDeadline")}
           if references is not None else {"deadlineCategory": "undefined", "transmittalDeadline": "undefined", "secondHouseReturnIfAmendedDeadline": "undefined"}),
        "textUrl": local_documents.get("textUrl"),
        "fiscalNoteUrl": local_documents.get("fiscalNoteUrl"),
        "amendmentsUrl": local_documents.get("amendmentsUrl"),
        "legalNoteUrl": local_documents.get("legalNoteUrl"),
        "isOnCalendar": identifier in bills_on_calendar,
    }


def compare_generated_bills(
    *,
    generated: list[dict[str, Any]],
    legacy: Path | None,
) -> dict[str, Any]:
    legacy_bills = read_json(legacy / "bills.json") if legacy is not None else []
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
            elif field in EMPTY_LIST_EQUIVALENT_FIELDS and generated_value == [] and legacy_value is None:
                matches = True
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
    legacy: Path | None,
    session_id: int,
    output: Path,
    report: Path,
    actions: Path = DEFAULT_GENERATED_ACTIONS,
    sine_die_date: date | None = None,
    annotations_path: Path = DEFAULT_BILL_ANNOTATIONS,
    articles_path: Path = DEFAULT_ARTICLES,
    documents: Path = DEFAULT_DOCUMENTS,
    calendar: Path = DEFAULT_GENERATED_CALENDAR,
) -> dict[str, Any]:
    records_root = state / "sessions" / str(session_id) / "bills" / "records"
    if not records_root.exists():
        raise FileNotFoundError(f"missing state bill records: {records_root}")
    legislators = load_legislator_lookup(state)
    roster = roster_lookup()
    subject_labels = load_subject_labels()
    bill_type_steps = load_bill_type_steps()
    annotations = load_bill_annotations(annotations_path)
    articles_by_bill = load_articles_by_bill(articles_path, roster=roster)
    veto_document_urls = load_veto_document_urls(documents)
    document_urls = load_document_urls(documents)
    bills_on_calendar = load_bills_on_calendar(calendar)
    reference_path = state / "sessions" / str(session_id) / "references.json"
    references = read_json(reference_path) if reference_path.exists() else None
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
            annotations=annotations,
            articles_by_bill=articles_by_bill,
            veto_document_urls=veto_document_urls,
            document_urls=document_urls,
            bills_on_calendar=bills_on_calendar,
            references=references,
        )
        for path in sorted(records_root.glob("*.json"))
    ]
    bills.sort(key=lambda bill: bill["identifier"])
    comparison = compare_generated_bills(generated=bills, legacy=legacy)
    if references is not None:
        comparison["sourceReferenceGaps"] = {
            "requesters": [bill["identifier"] for bill in bills if not bill.get("requestor")],
            "deadlineCategories": [bill["identifier"] for bill in bills if not bill.get("deadlineCategory")],
            "deadlineDates": [bill["identifier"] for bill in bills if bill.get("deadlineCategory") and
                              (not bill.get("transmittalDeadline") or not bill.get("secondHouseReturnIfAmendedDeadline"))],
        }

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".generated-bills-", dir=output.parent))
    try:
        write_json(temporary / "bills.json", bills)
        shutil.rmtree(output, ignore_errors=True)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    comparison["comparisonEnabled"] = legacy is not None
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived bill collection preview")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--legacy", type=Path, help="Optional archived data for comparison only")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--actions", type=Path, default=DEFAULT_GENERATED_ACTIONS)
    parser.add_argument("--calendar", type=Path, default=DEFAULT_GENERATED_CALENDAR)
    arguments = parser.parse_args()
    config = load_session_config(arguments.session_config)
    summary = build_generated_bills(
        state=arguments.state,
        legacy=arguments.legacy,
        session_id=config.session_id,
        output=arguments.output,
        report=arguments.report,
        actions=arguments.actions,
        calendar=arguments.calendar,
        sine_die_date=config.sine_die_date,
    )
    counts = summary["counts"]
    exact_fields = sum(1 for value in summary["fieldMismatches"].values() if value == 0)
    print(
        "Generated bill preview: "
        f"{counts['generatedBills']} bills; "
        + (f"{exact_fields}/{len(GENERATED_FIELDS)} fields match legacy exactly" if arguments.legacy else "legacy comparison disabled")
    )
    print(f"Bill parity report: {arguments.report}")


if __name__ == "__main__":
    main()
