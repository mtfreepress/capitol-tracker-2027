from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BILL_TYPES = ROOT / "inputs" / "procedure" / "bill-types.json"

APPROPRIATIONS_SUBCOMMITTEES = {
    "Joint Appropriations Section A — General Government",
    "Joint Appropriations Section B — Health and Human Services",
    "Joint Appropriations Section E — Education",
    "Joint Appropriations Section C — Natural Resources and Transportation",
    "Joint Appropriations Section D — Judicial Branch, Law Enforcement, and Justice",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_bill_type_steps(path: Path = DEFAULT_BILL_TYPES) -> dict[str, list[str]]:
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"bill type procedure config must be an object: {path}")
    steps: dict[str, list[str]] = {}
    for bill_type, value in data.items():
        if not isinstance(bill_type, str) or not isinstance(value, list):
            raise ValueError(f"invalid bill type procedure entry for {bill_type!r}")
        if not all(isinstance(step, str) for step in value):
            raise ValueError(f"bill type procedure steps must be strings for {bill_type!r}")
        steps[bill_type] = value
    return steps


def capitalize(value: str) -> str:
    return value[:1].upper() + value[1:]


def actions_with_flag(actions: list[dict[str, Any]], flag: str) -> list[dict[str, Any]]:
    return [action for action in actions if action.get(flag)]


def progress_flag_in_actions(actions: list[dict[str, Any]], flag: str) -> bool:
    return any(action.get(flag) for action in actions)


def first_action_with_flag(actions: list[dict[str, Any]], flag: str) -> dict[str, Any] | None:
    return next((action for action in actions if action.get(flag)), None)


def has_returned_with_amendments(actions: list[dict[str, Any]]) -> bool:
    return any(
        isinstance(action.get("description"), str)
        and (
            "Returned to House with Amendments" in action["description"]
            or "Returned to Senate with Amendments" in action["description"]
        )
        for action in actions
    )


def build_step(
    step: str,
    status: str,
    status_label: str | None,
    status_date: str | None,
) -> dict[str, Any]:
    return {
        "step": step,
        "status": status,
        "statusLabel": status_label,
        "statusDate": status_date,
    }


def update_from_committee_action(
    action: dict[str, Any] | None,
    *,
    default_status: str,
    default_label: str | None,
) -> tuple[str, str | None, str | None, bool]:
    status = default_status
    status_label = default_label
    has_passed_committee = False
    status_date = None
    if not action:
        return status, status_label, status_date, has_passed_committee
    if action.get("failed"):
        status, status_label = "blocked", "Voted down"
    if action.get("missedDeadline"):
        status, status_label = "blocked", "Missed deadline"
    if action.get("tabled"):
        status, status_label = "blocked", "Tabled"
    if action.get("withdrawn"):
        status, status_label = "blocked", "Withdrawn"
    if action.get("advanced"):
        status, status_label = "passed", "Advanced"
        has_passed_committee = True
    if action.get("blasted"):
        status, status_label = "passed", "Blasted to floor"
        has_passed_committee = True
    status_date = action.get("date")
    return status, status_label, status_date, has_passed_committee


def is_decisive_committee_action(action: dict[str, Any]) -> bool:
    return any(
        action.get(flag)
        for flag in (
            "advanced",
            "failed",
            "missedDeadline",
            "tabled",
            "withdrawn",
            "blasted",
        )
    )


def latest_decisive_committee_action(
    actions: list[dict[str, Any]],
) -> dict[str, Any] | None:
    return next(
        (action for action in reversed(actions) if is_decisive_committee_action(action)),
        None,
    )


def generate_progress(
    *,
    identifier: str,
    bill_type: str,
    first_chamber: str,
    actions: list[dict[str, Any]],
    sine_die_date: date | None,
    bill_type_steps: dict[str, list[str]] | None = None,
    evaluation_date: date | None = None,
) -> list[dict[str, Any]]:
    bill_type_steps = bill_type_steps or load_bill_type_steps()
    evaluation_date = evaluation_date or date.today()
    is_post_session = sine_die_date is not None and evaluation_date > sine_die_date
    steps = bill_type_steps.get(bill_type)
    if not steps:
        raise ValueError(f'Unhandled bill type "{bill_type}"')

    first_chamber_actions = [
        action for action in actions if action.get("billHolder") == first_chamber
    ]
    second_chamber = "senate" if first_chamber == "house" else "house"
    second_chamber_actions = [
        action for action in actions if action.get("billHolder") == second_chamber
    ]
    has_reached_governor = bool(actions_with_flag(actions, "transmittedToGovernor"))
    committee_actions_in_first_chamber = actions_with_flag(
        first_chamber_actions,
        "committeeAction",
    )
    first_chamber_committees = [
        committee
        for committee in dict.fromkeys(
            action.get("committee") for action in committee_actions_in_first_chamber
        )
        if committee not in APPROPRIATIONS_SUBCOMMITTEES
    ]
    first_committee = first_chamber_committees[0] if first_chamber_committees else None
    committee_actions_in_first_committee = [
        action
        for action in committee_actions_in_first_chamber
        if action.get("committee") == first_committee
    ]
    committee_actions_in_subsequent_committees = [
        action
        for action in committee_actions_in_first_chamber
        if action.get("committee") in first_chamber_committees[1:]
    ]

    has_been_introduced = False
    has_passed_a_committee = False
    has_passed_first_chamber = False
    has_passed_second_chamber = False
    reconciliation_necessary = False
    reconciliation_complete = False
    progression_steps: list[dict[str, Any]] = []

    for step in steps:
        if step == "introduced":
            introduced_step = first_action_with_flag(actions, "introduction")
            has_been_introduced = introduced_step is not None
            progression_steps.append(
                build_step(
                    step,
                    "passed" if has_been_introduced else "future",
                    "Introduced" if has_been_introduced else "Not introduced",
                    introduced_step["date"] if has_been_introduced else None,
                )
            )

        elif step == "first committee":
            status, status_label, status_date = "future", None, None
            if has_been_introduced:
                status, status_label = "current", "Pending"
            if has_been_introduced and committee_actions_in_first_chamber:
                status, status_label, status_date, committee_passed = (
                    update_from_committee_action(
                        latest_decisive_committee_action(
                            committee_actions_in_first_committee
                        ),
                        default_status=status,
                        default_label=status_label,
                    )
                )
                has_passed_a_committee = has_passed_a_committee or committee_passed
            progression_steps.append(build_step(step, status, status_label, status_date))

        elif step == "first chamber":
            status, status_label, status_date = "future", None, None
            if has_passed_a_committee:
                status, status_label = "current", "Pending"
                floor_actions = actions_with_flag(
                    first_chamber_actions,
                    "firstChamberFloorAction",
                )
                if floor_actions:
                    last_floor_action = floor_actions[-1]
                    if last_floor_action.get("failed"):
                        status, status_label = "blocked", "Voted down"
                    if last_floor_action.get("preliminaryPassage"):
                        status, status_label = "current", "Passed preliminary floor vote"
                    if last_floor_action.get("finalPassage"):
                        status = "passed"
                        status_label = f"Passed {capitalize(first_chamber)}"
                        has_passed_first_chamber = True
                    status_date = last_floor_action.get("date")
                elif committee_actions_in_subsequent_committees:
                    status, status_label, status_date, committee_passed = (
                        update_from_committee_action(
                            latest_decisive_committee_action(
                                committee_actions_in_subsequent_committees
                            ),
                            default_status=status,
                            default_label=status_label,
                        )
                    )
                    has_passed_a_committee = has_passed_a_committee or committee_passed
            progression_steps.append(build_step(step, status, status_label, status_date))

        elif step == "second chamber":
            status, status_label, status_date = "future", None, None
            if has_passed_first_chamber:
                status, status_label = "current", "Pending"
                second_actions = actions_with_flag(second_chamber_actions, "secondChamberAction")
                if second_actions:
                    last_floor_action = second_actions[-1]
                    if last_floor_action.get("failed"):
                        status, status_label = "blocked", "Voted down"
                    if last_floor_action.get("preliminaryPassage"):
                        status, status_label = "current", "Passed preliminary vote"
                    if last_floor_action.get("finalPassage"):
                        status = "passed"
                        status_label = f"Passed {capitalize(second_chamber)}"
                        has_passed_second_chamber = True
                        reconciliation_necessary = has_returned_with_amendments(actions)
                    status_date = last_floor_action.get("date")
            progression_steps.append(build_step(step, status, status_label, status_date))

        elif step == "reconciliation":
            status, status_label, status_date = "skipped", None, None
            if reconciliation_necessary:
                status, status_label = "current", "Pending"
                reconciliation_actions = actions_with_flag(actions, "reconciliationAction")
                if reconciliation_actions:
                    last_reconciliation_action = reconciliation_actions[-1]
                    if last_reconciliation_action.get("advanced"):
                        status, status_label = "passed", "Reconciled"
                        reconciliation_complete = True
                    status_date = last_reconciliation_action.get("date")
            progression_steps.append(build_step(step, status, status_label, status_date))

        elif step == "governor":
            status, status_label, status_date = "future", None, None
            if has_reached_governor or (
                has_passed_second_chamber
                and (not reconciliation_necessary or reconciliation_complete)
            ):
                status, status_label = "current", "Pending"
                governor_actions = actions_with_flag(actions, "governorAction")
                became_law = progress_flag_in_actions(actions, "ultimatelyPassed")
                if not governor_actions and became_law:
                    status, status_label = "passed", "Became law unsigned"
                elif governor_actions:
                    last_governor_action = governor_actions[-1]
                    house_overrode = progress_flag_in_actions(
                        governor_actions,
                        "vetoOverriddenHouse",
                    )
                    senate_overrode = progress_flag_in_actions(
                        governor_actions,
                        "vetoOverriddenSenate",
                    )
                    legislature_overrode = progress_flag_in_actions(
                        governor_actions,
                        "vetoOverridden",
                    )
                    if last_governor_action.get("lineItemVetoed"):
                        if is_post_session:
                            status, status_label = "passed", "Became law with line-item vetoes"
                        else:
                            status_label = "Line-item veto: awaiting legislative action"
                    if last_governor_action.get("signed"):
                        status, status_label = "passed", "Signed"
                    if last_governor_action.get("vetoed"):
                        status, status_label = "blocked", "Vetoed"
                    if last_governor_action.get("amendmentSuggested"):
                        status_label = "Amendment suggested"
                    if last_governor_action.get("vetoOverridePending") or (
                        (house_overrode or senate_overrode)
                        and not last_governor_action.get("vetoOverrideFailed")
                    ):
                        status, status_label = "blocked", "Veto Override Pending"
                    if (
                        legislature_overrode
                        or last_governor_action.get("vetoOverridden")
                        or (house_overrode and senate_overrode)
                    ):
                        status, status_label = "passed", "Veto Overridden"
                    status_date = last_governor_action.get("date")
            progression_steps.append(build_step(step, status, status_label, status_date))

    if is_post_session:
        first_committee_idx = next(
            (index for index, step in enumerate(progression_steps) if step["step"] == "first committee"),
            -1,
        )
        if first_committee_idx != -1:
            last_committee_action = (
                committee_actions_in_first_committee[-1]
                if committee_actions_in_first_committee
                else None
            )
            if (
                last_committee_action
                and last_committee_action.get("key") == "Taken from Table in Committee"
                and (
                    not last_committee_action.get("vote")
                    or last_committee_action.get("vote", {}).get("motionPassed") is False
                )
            ):
                progression_steps[first_committee_idx]["status"] = "blocked"
                progression_steps[first_committee_idx]["statusLabel"] = "Blast motion not taken up"
                progression_steps[first_committee_idx]["statusDate"] = (
                    last_committee_action.get("date")
                )

        blocked_found = False
        for progress_step in progression_steps:
            if blocked_found:
                progress_step["status"] = "future"
                progress_step["statusLabel"] = None
                progress_step["statusDate"] = None
            if progress_step["status"] == "blocked":
                blocked_found = True

        bill_ultimately_passed = progress_flag_in_actions(actions, "ultimatelyPassed")
        if (
            first_committee_idx != -1
            and progression_steps[first_committee_idx]["status"] == "current"
            and not bill_ultimately_passed
        ):
            progression_steps[first_committee_idx]["status"] = "blocked"
            progression_steps[first_committee_idx]["statusLabel"] = (
                "No committee action before deadline"
            )

        first_chamber_idx = next(
            (
                index
                for index, step in enumerate(progression_steps)
                if step["step"] == "first chamber" and step["status"] in ("current", "future")
            ),
            -1,
        )
        any_blocked_before_first = (
            any(step["status"] == "blocked" for step in progression_steps[:first_chamber_idx])
            if first_chamber_idx != -1
            else False
        )
        committee_passed = (
            first_committee_idx != -1
            and progression_steps[first_committee_idx]["status"] == "passed"
        )
        if (
            first_chamber_idx != -1
            and not any_blocked_before_first
            and committee_passed
            and not bill_ultimately_passed
        ):
            progression_steps[first_chamber_idx]["status"] = "blocked"
            progression_steps[first_chamber_idx]["statusLabel"] = (
                f"Failed in {capitalize(first_chamber)}"
            )

        second_chamber_idx = next(
            (
                index
                for index, step in enumerate(progression_steps)
                if step["step"] == "second chamber" and step["status"] in ("current", "future")
            ),
            -1,
        )
        any_blocked_before_second = (
            any(step["status"] == "blocked" for step in progression_steps[:second_chamber_idx])
            if second_chamber_idx != -1
            else False
        )
        has_transmitted_to_second = any(
            action.get("key") == f"Transmitted to {capitalize(second_chamber)}"
            for action in actions
        )
        if (
            second_chamber_idx != -1
            and not any_blocked_before_second
            and has_transmitted_to_second
        ):
            second_chamber_name = "Senate" if first_chamber == "house" else "House"
            progression_steps[second_chamber_idx]["status"] = "blocked"
            progression_steps[second_chamber_idx]["statusLabel"] = (
                f"Failed in {second_chamber_name}"
            )

        reconciliation_idx = next(
            (
                index
                for index, step in enumerate(progression_steps)
                if step["step"] == "reconciliation"
            ),
            -1,
        )
        if (
            reconciliation_idx != -1
            and has_reached_governor
            and progression_steps[reconciliation_idx]["status"] != "passed"
        ):
            progression_steps[reconciliation_idx]["status"] = "skipped"
            progression_steps[reconciliation_idx]["statusLabel"] = "Not required"

        any_blocked_before_reconciliation = (
            any(step["status"] == "blocked" for step in progression_steps[:reconciliation_idx])
            if reconciliation_idx != -1
            else False
        )
        if (
            reconciliation_idx != -1
            and not any_blocked_before_reconciliation
            and progression_steps[reconciliation_idx]["status"] not in ("skipped", "passed")
        ):
            progression_steps[reconciliation_idx]["status"] = "blocked"
            progression_steps[reconciliation_idx]["statusLabel"] = (
                "No agreement between chambers"
            )

    bill_ultimately_passed = progress_flag_in_actions(actions, "ultimatelyPassed")
    first_chamber_idx = next(
        (index for index, step in enumerate(progression_steps) if step["step"] == "first chamber"),
        -1,
    )
    second_chamber_idx = next(
        (index for index, step in enumerate(progression_steps) if step["step"] == "second chamber"),
        -1,
    )
    reconciliation_idx = next(
        (index for index, step in enumerate(progression_steps) if step["step"] == "reconciliation"),
        -1,
    )
    if (has_reached_governor or bill_ultimately_passed) and first_chamber_idx != -1:
        progression_steps[first_chamber_idx]["status"] = "passed"
        progression_steps[first_chamber_idx]["statusLabel"] = f"Passed {capitalize(first_chamber)}"
    if (has_reached_governor or bill_ultimately_passed) and second_chamber_idx != -1:
        progression_steps[second_chamber_idx]["status"] = "passed"
        progression_steps[second_chamber_idx]["statusLabel"] = f"Passed {capitalize(second_chamber)}"
    if (has_reached_governor or bill_ultimately_passed) and reconciliation_idx != -1:
        progression_steps[reconciliation_idx]["status"] = "skipped"
        progression_steps[reconciliation_idx]["statusLabel"] = "Not required"

    return progression_steps
