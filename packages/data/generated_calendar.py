from __future__ import annotations

import argparse
import calendar as month_calendar
import collections
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from packages.data.release import canonical_json
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ACTIONS = ROOT / ".artifacts" / "generated" / "actions"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "calendar" / "calendar.json"
DEFAULT_REPORT = ROOT / ".artifacts" / "calendar-parity.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def parse_date(value: str) -> date:
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.tzinfo:
            moment = moment.astimezone(ZoneInfo("America/Denver"))
        return moment.date()
    if len(value) == 10 and value[2] == "/" and value[5] == "/":
        return date(int(value[6:10]), int(value[0:2]), int(value[3:5]))
    return datetime.strptime(value, "%m/%d/%Y").date()


def date_key(value: str) -> str:
    return parse_date(value).strftime("%m-%d-%Y")


def date_label(key: str) -> str:
    return key.replace("-", "/")


def action_wrapper(action: dict[str, Any]) -> dict[str, Any]:
    data = dict(action)
    vote = data.pop("vote", None)
    return {"vote": vote, "data": data}


def load_generated_actions(actions: Path = DEFAULT_ACTIONS) -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = []
    for path in sorted(actions.glob("*-actions.json")):
        data = read_json(path)
        if isinstance(data, list):
            loaded.extend(action for action in data if isinstance(action, dict))
    return loaded


def empty_day(key: str) -> dict[str, Any]:
    return {
        "key": key,
        "date": date_label(key),
        "hearings": [],
        "floorDebates": [],
        "finalVotes": [],
        "annotation": None,
        "billsInvolved": [],
    }


def add_bill(day: dict[str, Any], bill: str | None) -> None:
    if bill and bill not in day["billsInvolved"]:
        day["billsInvolved"].append(bill)


def calendar_action_date(action: dict[str, Any]) -> str | None:
    if action.get("committeeHearingTime"):
        return action.get("committeeHearingTime")
    if action.get("committeeAction"):
        return action.get("date")
    if action.get("scheduledForFloorDebate") or action.get("scheduledForFinalVote"):
        return action.get("date")
    return None


def build_calendar(
    actions: list[dict[str, Any]],
    *,
    today: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    today = today or date.today()
    canceled_hearings = {
        f"{action.get('bill')}|{action.get('committee')}|{action.get('committeeHearingTime')}"
        for action in actions
        if action.get("description") == "Hearing Canceled"
    }
    date_map: dict[str, dict[str, Any]] = {}

    for action in actions:
        if action.get("description") == "Hearing Canceled":
            continue
        if action.get("committeeHearingTime") and action.get("committee"):
            hearing_key = f"{action.get('bill')}|{action.get('committee')}|{action.get('committeeHearingTime')}"
            if hearing_key in canceled_hearings:
                continue

        action_date = calendar_action_date(action)
        if not action_date:
            continue
        parsed_action_date = parse_date(action_date)
        if end_date is not None and parsed_action_date > end_date:
            continue
        key = date_key(action_date)
        day = date_map.setdefault(key, empty_day(key))
        wrapped = action_wrapper(action)

        if action.get("committeeHearingTime") or action.get("committeeAction"):
            day["hearings"].append(wrapped)
        if action.get("scheduledForFloorDebate"):
            day["floorDebates"].append(wrapped)
        if action.get("scheduledForFinalVote"):
            day["finalVotes"].append(wrapped)
        add_bill(day, action.get("bill"))

    active_dates = {
        key
        for key, day in date_map.items()
        if day["hearings"] or day["floorDebates"] or day["finalVotes"]
    }
    for key, day in date_map.items():
        day["hasActivity"] = key in active_dates

    for key in list(date_map):
        parsed = parse_date(date_label(key))
        days_in_month = month_calendar.monthrange(parsed.year, parsed.month)[1]
        for day_number in range(1, days_in_month + 1):
            expanded_key = f"{parsed.month:02d}-{day_number:02d}-{parsed.year}"
            date_map.setdefault(expanded_key, empty_day(expanded_key))

    sorted_keys = sorted(date_map, key=lambda key: parse_date(date_label(key)))
    active_keys_sorted = sorted(active_dates, key=lambda key: parse_date(date_label(key)))
    previous_active_days = [
        key
        for key in active_keys_sorted
        if parse_date(date_label(key)) <= today
    ]
    most_recent_active_day = (
        previous_active_days[-1]
        if previous_active_days
        else (active_keys_sorted[0] if active_keys_sorted else None)
    )

    dates = [
        {
            **date_map[key],
            "billsInvolved": sorted(date_map[key]["billsInvolved"]),
        }
        for key in sorted_keys
    ]
    date_map = {day["key"]: day for day in dates}
    return {
        "dates": dates,
        "dateKeys": sorted_keys,
        "dateMap": date_map,
        "billsOnCalendar": sorted({bill for day in dates for bill in day["billsInvolved"]}),
        "datesOnCalendar": [date_label(key) for key in sorted_keys],
        "scheduledHearings": [
            action_wrapper(action)
            for action in actions
            if action.get("committeeHearingTime")
            and action.get("description") != "Hearing Canceled"
            and (
                f"{action.get('bill')}|{action.get('committee')}|{action.get('committeeHearingTime')}"
                not in canceled_hearings
            )
            and (end_date is None or parse_date(action["committeeHearingTime"]) <= end_date)
        ],
        "scheduledFloorDebates": [
            action_wrapper(action)
            for action in actions
            if action.get("scheduledForFloorDebate")
            and action.get("date")
            and (end_date is None or parse_date(action["date"]) <= end_date)
        ],
        "scheduledFinalVotes": [
            action_wrapper(action)
            for action in actions
            if action.get("scheduledForFinalVote")
            and action.get("date")
            and (end_date is None or parse_date(action["date"]) <= end_date)
        ],
        "calendarAnnotations": {},
        "activeDates": sorted(active_dates, key=lambda key: parse_date(date_label(key))),
        "mostRecentActiveDay": most_recent_active_day,
    }


def compare_calendar(generated: dict[str, Any], legacy_path: Path | None = None) -> dict[str, Any]:
    legacy = read_json(legacy_path) if legacy_path is not None and legacy_path.exists() else {}
    fields = (
        "dateKeys",
        "billsOnCalendar",
        "datesOnCalendar",
        "activeDates",
        "mostRecentActiveDay",
    )
    field_matches = {}
    field_mismatches = {}
    examples = []
    for field in fields:
        matches = generated.get(field) == legacy.get(field)
        field_matches[field] = 1 if matches else 0
        field_mismatches[field] = 0 if matches else 1
        if not matches:
            examples.append(
                {
                    "field": field,
                    "generatedCount": len(generated.get(field) or []) if isinstance(generated.get(field), list) else generated.get(field),
                    "legacyCount": len(legacy.get(field) or []) if isinstance(legacy.get(field), list) else legacy.get(field),
                }
            )
    generated_date_map = generated.get("dateMap") or {}
    legacy_date_map = legacy.get("dateMap") or {}
    day_counts = collections.Counter()
    for key, day in generated_date_map.items():
        old = legacy_date_map.get(key) or {}
        for field in ("hearings", "floorDebates", "finalVotes", "billsInvolved"):
            if len(day.get(field) or []) == len(old.get(field) or []):
                day_counts[f"{field}CountMatches"] += 1
            else:
                day_counts[f"{field}CountMismatches"] += 1
    return {
        "counts": {
            "generatedDays": len(generated_date_map),
            "legacyDays": len(legacy_date_map),
            "generatedScheduledHearings": len(generated.get("scheduledHearings") or []),
            "legacyScheduledHearings": len(legacy.get("scheduledHearings") or []),
            "generatedScheduledFloorDebates": len(generated.get("scheduledFloorDebates") or []),
            "legacyScheduledFloorDebates": len(legacy.get("scheduledFloorDebates") or []),
            "generatedScheduledFinalVotes": len(generated.get("scheduledFinalVotes") or []),
            "legacyScheduledFinalVotes": len(legacy.get("scheduledFinalVotes") or []),
            **dict(day_counts),
        },
        "fieldMatches": field_matches,
        "fieldMismatches": field_mismatches,
        "examples": examples,
    }


def build_generated_calendar(
    *,
    actions: Path = DEFAULT_ACTIONS,
    output: Path = DEFAULT_OUTPUT,
    report: Path = DEFAULT_REPORT,
    legacy: Path | None = None,
    session_config: Path = DEFAULT_SESSION_CONFIG,
) -> dict[str, Any]:
    config = load_session_config(session_config)
    calendar = build_calendar(load_generated_actions(actions), end_date=config.sine_die_date)
    comparison = compare_calendar(calendar, legacy)
    write_json(output, calendar)
    comparison["comparisonEnabled"] = legacy is not None
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived calendar data")
    parser.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--legacy", type=Path, help="Optional archived data for comparison only")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    arguments = parser.parse_args()
    summary = build_generated_calendar(
        actions=arguments.actions,
        output=arguments.output,
        report=arguments.report,
        legacy=arguments.legacy,
        session_config=arguments.session_config,
    )
    counts = summary["counts"]
    print(
        "Generated calendar: "
        f"{counts['generatedDays']} days; "
        f"{counts['generatedScheduledHearings']} hearings; "
        f"{counts['generatedScheduledFloorDebates']} floor debates; "
        f"{counts['generatedScheduledFinalVotes']} final votes"
    )
    print(f"Calendar parity report: {arguments.report}")


if __name__ == "__main__":
    main()
