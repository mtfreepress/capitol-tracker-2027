from __future__ import annotations

import argparse
import collections
import csv
import json
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from packages.data.release import canonical_json

from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMMITTEES = configured_input("committees", default=ROOT / "inputs/committees/committees.csv")
DEFAULT_ROSTER = configured_input("lawmakerRoster")
DEFAULT_ACTIONS = ROOT / ".artifacts" / "generated" / "actions"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "committees"
DEFAULT_REPORT = ROOT / ".artifacts" / "committee-parity.json"
ROLE_LABELS = {
    "chair": "Chair",
    "vice-chair": "Vice Chair",
    "vice chair": "Vice Chair",
    "member": "Member",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def read_committee_rows(path: Path = DEFAULT_COMMITTEES) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def normalize_committee_name(value: str) -> str:
    return (
        value.replace(",", "")
        .replace("—", "-")
        .replace("–", "-")
        .replace("Long-Range", "Long Range")
        .replace("Executive Branch Review", "Executive Review Committee")
        .replace("Energy Technology and Federal Relations", "Energy and Telecommunications")
        .replace("Judicial Branch Law Enforcement and Justice", "Judicial Branch Law Enforcement and Justice")
        .lower()
    )


def committee_name_lookup(rows: list[dict[str, str]]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for row in rows:
        key = row["committeeKey"]
        display = row["displayName"]
        variants = {
            display,
            display.replace(", and ", " and "),
            display.replace(",", ""),
            display.replace(" — ", " "),
        }
        for variant in variants:
            lookup[normalize_committee_name(variant)] = key
    return lookup


def bill_id(value: str | None) -> str:
    return (value or "").replace(" ", "").replace("-", "").upper()


def display_role(value: str | None) -> str:
    return ROLE_LABELS.get((value or "member").strip().lower(), (value or "Member").strip().title())


def committee_members(
    roster: list[dict[str, Any]],
    *,
    committee_key: str,
) -> list[dict[str, str | None]]:
    members: list[dict[str, str | None]] = []
    for lawmaker in roster:
        for assignment in lawmaker.get("committees") or []:
            if assignment.get("committee") != committee_key:
                continue
            members.append(
                {
                    "name": lawmaker.get("name"),
                    "party": lawmaker.get("party"),
                    "locale": lawmaker.get("locale"),
                    "role": display_role(assignment.get("role")),
                }
            )
    role_order = {"Chair": 0, "Vice Chair": 1, "Member": 2}
    return sorted(
        members,
        key=lambda member: (
            role_order.get(str(member.get("role")), 99),
            str(member.get("party") or ""),
            str(member.get("name") or ""),
        ),
    )


def empty_stats() -> dict[str, Any]:
    return {
        "bills": set(),
        "billsWithdrawn": set(),
        "billsHeard": set(),
        "billsScheduled": set(),
        "billsScheduledByDay": collections.defaultdict(list),
        "billsFailed": set(),
        "billsAdvanced": set(),
        "billsBlasted": set(),
    }


def action_date(value: str | None) -> date | None:
    if not value:
        return None
    if len(value) == 10 and value[2] == "/" and value[5] == "/":
        return date(int(value[6:10]), int(value[0:2]), int(value[3:5]))
    try:
        return datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        return None


def load_generated_actions(actions: Path = DEFAULT_ACTIONS) -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = []
    for path in sorted(actions.glob("*-actions.json")):
        data = read_json(path)
        if isinstance(data, list):
            loaded.extend(action for action in data if isinstance(action, dict))
    return loaded


def committee_stats(
    actions: list[dict[str, Any]],
    *,
    name_to_key: dict[str, str],
    today: date | None = None,
) -> dict[str, dict[str, Any]]:
    today = today or date.today()
    stats: dict[str, dict[str, Any]] = collections.defaultdict(empty_stats)
    global_withdrawals: set[str] = set()

    for action in actions:
        description = str(action.get("description") or "").lower()
        if "withdrawn" in description:
            global_withdrawals.add(bill_id(action.get("bill")))

    for action in actions:
        committee_name = action.get("committee")
        if not isinstance(committee_name, str):
            continue
        committee_key = name_to_key.get(normalize_committee_name(committee_name))
        if not committee_key:
            continue

        bill = bill_id(action.get("bill"))
        if not bill:
            continue
        current = stats[committee_key]
        current["bills"].add(bill)

        description = str(action.get("description") or "").lower()
        parsed_date = action_date(action.get("date"))
        if "withdrawn" in description or "missed deadline" in description:
            current["billsWithdrawn"].add(bill)
        if "hearing" in description:
            if parsed_date and parsed_date >= today:
                current["billsScheduled"].add(bill)
                current["billsScheduledByDay"][action.get("date")].append(bill)
            else:
                current["billsHeard"].add(bill)
        if "tabled" in description or "failed" in description or "not passed" in description or "not concurred" in description:
            current["billsFailed"].add(bill)
        if "passed" in description or "concurred" in description:
            if "not passed" not in description and "not concurred" not in description:
                current["billsAdvanced"].add(bill)
        if "taken from committee" in description:
            current["billsBlasted"].add(bill)

    for bill in global_withdrawals:
        for current in stats.values():
            if bill in current["bills"]:
                current["billsWithdrawn"].add(bill)

    return stats


def stats_record(stats: dict[str, Any]) -> dict[str, Any]:
    bills = stats["bills"]
    bills_unscheduled = bills - stats["billsHeard"] - stats["billsScheduled"] - stats["billsWithdrawn"]
    bills_awaiting_vote = (
        stats["billsHeard"]
        - stats["billsFailed"]
        - stats["billsAdvanced"]
        - stats["billsBlasted"]
        - stats["billsWithdrawn"]
    )
    return {
        "bills": sorted(bills),
        "billCount": len(bills),
        "billsWithdrawn": sorted(stats["billsWithdrawn"]),
        "billsUnscheduled": sorted(bills_unscheduled),
        "billsScheduled": sorted(stats["billsScheduled"]),
        "billsScheduledByDay": [
            {"day": day, "bills": sorted(set(bills))}
            for day, bills in sorted(stats["billsScheduledByDay"].items())
        ],
        "billsAwaitingVote": sorted(bills_awaiting_vote),
        "billsFailed": sorted(stats["billsFailed"]),
        "billsAdvanced": sorted(stats["billsAdvanced"]),
        "billsBlasted": sorted(stats["billsBlasted"]),
    }


def build_committees(
    *,
    committee_rows: list[dict[str, str]],
    roster: list[dict[str, Any]],
    stats: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    committees: list[dict[str, Any]] = []
    for index, row in enumerate(committee_rows, start=1):
        key = row["committeeKey"]
        members = committee_members(roster, committee_key=key)
        if not members and key.endswith("conference"):
            continue
        current_stats = stats_record(stats[key]) if key in stats else stats_record(empty_stats())
        committees.append(
            {
                "id": index,
                "name": row["displayName"],
                "key": key,
                "chamber": row["chamber"],
                "time": row["usualTime"],
                "type": row["type"],
                **current_stats,
                "members": members,
            }
        )
    return committees


def compare_committees(
    *,
    generated: list[dict[str, Any]],
    legacy_path: Path | None = None,
) -> dict[str, Any]:
    legacy = read_json(legacy_path) if legacy_path is not None and legacy_path.exists() else []
    legacy_by_key = {committee.get("key"): committee for committee in legacy if isinstance(committee, dict)}
    compared = 0
    field_matches = collections.Counter()
    field_mismatches = collections.Counter()
    examples: list[dict[str, Any]] = []
    fields = ("name", "chamber", "time", "type", "bills", "billCount", "members")
    for committee in generated:
        key = committee["key"]
        old = legacy_by_key.get(key)
        if not old:
            examples.append({"key": key, "field": "missingLegacyCommittee"})
            continue
        compared += 1
        for field in fields:
            if committee.get(field) == old.get(field):
                field_matches[field] += 1
            else:
                field_mismatches[field] += 1
                if len(examples) < 25:
                    examples.append(
                        {
                            "key": key,
                            "field": field,
                            "generated": committee.get(field),
                            "legacy": old.get(field),
                        }
                    )
    return {
        "counts": {
            "generatedCommittees": len(generated),
            "legacyCommittees": len(legacy_by_key),
            "committeesCompared": compared,
            "missingLegacyCommittees": len(generated) - compared,
        },
        "fieldMatches": {field: field_matches[field] for field in fields},
        "fieldMismatches": {field: field_mismatches[field] for field in fields},
        "examples": examples,
    }


def build_generated_committees(
    *,
    committees_path: Path = DEFAULT_COMMITTEES,
    roster_path: Path = DEFAULT_ROSTER,
    actions_path: Path = DEFAULT_ACTIONS,
    output: Path = DEFAULT_OUTPUT,
    report: Path = DEFAULT_REPORT,
    legacy_path: Path | None = None,
) -> dict[str, Any]:
    rows = read_committee_rows(committees_path)
    roster = read_json(roster_path)
    actions = load_generated_actions(actions_path)
    stats = committee_stats(actions, name_to_key=committee_name_lookup(rows))
    committees = build_committees(committee_rows=rows, roster=roster, stats=stats)
    comparison = compare_committees(generated=committees, legacy_path=legacy_path)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".generated-committees-", dir=output.parent))
    try:
        write_json(temporary / "committees.json", committees)
        shutil.rmtree(output, ignore_errors=True)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    comparison["comparisonEnabled"] = legacy_path is not None
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived committee collection preview")
    parser.add_argument("--committees", type=Path, default=DEFAULT_COMMITTEES)
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER)
    parser.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--legacy", type=Path, help="Optional archived committees for comparison")
    arguments = parser.parse_args()
    summary = build_generated_committees(
        committees_path=arguments.committees,
        roster_path=arguments.roster,
        actions_path=arguments.actions,
        output=arguments.output,
        report=arguments.report,
        legacy_path=arguments.legacy,
    )
    counts = summary["counts"]
    print(
        "Generated committee preview: "
        f"{counts['generatedCommittees']} committees; "
        + (f"{counts['committeesCompared']} matched legacy keys" if arguments.legacy else "legacy comparison disabled")
    )
    print(f"Committee parity report: {arguments.report}")


if __name__ == "__main__":
    main()
