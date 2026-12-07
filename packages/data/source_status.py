"""Translate the current API's action/result pairs without consulting old snapshots.

The API moved outcomes out of billStatusCode.name. Keep this translation separate
from presentation flags so both generation and its preflight use the same rules.
"""
from __future__ import annotations

import re


class UnknownSourceStatus(ValueError):
    pass


def action_name(status: dict) -> str:
    raw = (status.get("billStatusCode") or {}).get("name") or ""
    match = re.match(r"^(\([^)]+\)\s*)(.*)$", raw)
    prefix, name = (match.group(1), match.group(2)) if match else ("", raw)
    result = status.get("result")
    outcomes = {
        "BILL_PASSED": "Bill Passed", "BILL_PASSED_AS_AMENDED": "Bill Passed as Amended",
        "BILL_NOT_PASSED": "Bill Not Passed", "BILL_NOT_PASSED_AS_AMENDED": "Bill Not Passed as Amended",
        "BILL_CONCURRED": "Bill Concurred", "BILL_CONCURRED_AS_AMENDED": "Bill Concurred as Amended",
        "BILL_NOT_CONCURRED": "Bill Not Concurred", "BILL_NOT_CONCURRED_AS_AMENDED": "Bill Not Concurred as Amended",
        "RESOLUTION_ADOPTED": "Resolution Adopted", "RESOLUTION_ADOPTED_AS_AMENDED": "Resolution Adopted as Amended",
        "RESOLUTION_FAILED": "Resolution Not Adopted",
    }
    if name in {"Committee Executive Action", "Committee Report"}:
        if result not in outcomes:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name += "--" + outcomes[result]
    elif name in {"2nd Reading", "3rd Reading"}:
        labels = {
            "BILL_PASSED": "Passed", "BILL_CONCURRED": "Concurred",
            "BILL_PASSED_AS_AMENDED": "Passed as Amended", "BILL_CONCURRED_AS_AMENDED": "Concurred as Amended",
            "BILL_NOT_PASSED": "Pass Motion Failed" if name == "2nd Reading" else "Failed",
            "BILL_NOT_PASSED_AS_AMENDED": "Pass as Amended Motion Failed",
            "BILL_NOT_CONCURRED": "Concur Motion Failed" if name == "2nd Reading" else "Failed",
            "BILL_NOT_CONCURRED_AS_AMENDED": "Concur as Amended Motion Failed",
        }
        if result in {"RESOLUTION_ADOPTED", "RESOLUTION_FAILED"}:
            name = "Resolution Adopted" if result == "RESOLUTION_ADOPTED" else "Resolution Failed"
        elif result in labels:
            name += " " + labels[result]
        else:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
    elif name in {"Motion", "2nd Reading Motion to Amend"}:
        if result not in {"MOTION_CARRIED", "MOTION_FAILED"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name += " Carried" if result == "MOTION_CARRIED" else " Failed"
    elif re.fullmatch(r"[23](?:nd|rd) Reading (?:Free )?Conference Committee Report", name):
        if result not in {"REPORT_ADOPTED", "REPORT_REJECTED"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name += " Adopted" if result == "REPORT_ADOPTED" else " Rejected"
    elif re.fullmatch(r"[23](?:nd|rd) Reading (?:House|Senate) Amendments", name):
        if result not in {"BILL_CONCURRED_AS_AMENDED", "BILL_NOT_CONCURRED_AS_AMENDED"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        chamber = "House" if "House" in name else "Senate"
        passed = result == "BILL_CONCURRED_AS_AMENDED"
        name = (name + (" Concurred" if passed else " Not Concurred")) if name.startswith("2nd") else (
            "3rd Reading " + ("Passed" if passed else "Not Passed") + " as Amended by " + chamber)
    elif re.fullmatch(r"[23](?:nd|rd) Reading Governor's Amendments", name):
        if result not in {"BILL_CONCURRED_AS_AMENDED", "BILL_NOT_CONCURRED_AS_AMENDED"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name = name.replace("Governor's Amendments", "Governor's Proposed Amendments")
        name += " Adopted" if result == "BILL_CONCURRED_AS_AMENDED" else " Not Adopted"
    elif name == "Veto Override":
        if result not in {"VETO_OVERRIDDEN", "VETO_NOT_OVERRIDDEN"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name = "Veto Overridden by Legislature" if result == "VETO_OVERRIDDEN" else "Veto Override Failed in Legislature"
    elif name == "Reconsidered Previous Action":
        if result not in {"REVOTE_ON_PREVIOUS_ACTION", "NO_REVOTE_ON_PREVIOUS_ACTION"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        # The new API no longer says which reading the bill returns to.
        name = "Reconsidered Previous Action" if result == "REVOTE_ON_PREVIOUS_ACTION" else "Motion to Reconsider Failed"
    elif name == "Take from Committee; Place on 2nd Reading":
        if result not in {None, "MOTION_CARRIED", "MOTION_FAILED"}:
            raise UnknownSourceStatus(f"{raw}: unknown result {result!r}")
        name = "Take from Committee Motion Failed" if result == "MOTION_FAILED" else "Taken from Committee; Placed on 2nd Reading"
    elif name == "2nd Reading Indefinitely Postponed" and result == "MOTION_FAILED":
        name = "2nd Reading Indefinitely Postpone Motion Failed"
    else:
        # These results accompany unchanged, already explicit action names.
        expected = {"Tabled in Committee": "BILL_TABLED", "Taken from Table in Committee": "BILL_REMOVED_FROM_TABLE",
                    "2nd Reading Indefinitely Postponed": "MOTION_CARRIED"}
        if result is not None and result != expected.get(name):
            raise UnknownSourceStatus(f"{raw}: unexpected result {result!r}")
        name = {
            "1st Reading": "First Reading", "Died in Committee": "Died in Standing Committee",
            "Returned with Governor's Amendments": "Returned with Governor's Proposed Amendments",
            "Veto Override Vote in Progress": "Veto Override Vote Mail Poll in Progress",
            "3rd Reading; 2nd Chamber Vote Required": "3rd Reading Failed; 2nd House Vote Required",
        }.get(name, name)
    return prefix + name


def category_name(status: dict) -> str | None:
    """Prefer the per-action category; code defaults can describe the wrong chamber."""
    category = status.get("billProgressCategory")
    if category is None:
        category = (status.get("billStatusCode") or {}).get("billProgressCategory")
    return (category or {}).get("description")


def bill_status_key(record: dict) -> str | None:
    statuses = (record.get("draft") or {}).get("billStatuses") or []
    if not statuses:
        return None
    status = statuses[-1]
    category = category_name(status)
    # Preserve archived response behavior, where all semantics were in the name.
    modern = "result" in status or "billProgressCategory" in status
    if not modern:
        return category
    name = action_name(status).split(") ", 1)[-1]
    if category in {"Bill or Draft Died", "Progress Stopped"}:
        if name == "Draft On Hold":
            return "In Drafting Process"
        if name == "Tabled in Committee":
            chamber = (status.get("billStatusCode") or {}).get("chamber")
            origin = "HOUSE" if (record.get("billType") or {}).get("code", "").startswith("H") else "SENATE"
            return "In First House Committee--Tabled" if chamber == origin else "In Second House Committee--Tabled"
        return "Probably Dead"
    if category == "Governor's Veto Process":
        return "In Process to Attempt Override of Governor 's Veto" if "in Progress" in name else (
            "Became Law" if name == "Veto Overridden by Legislature" else "Probably Dead")
    if category == "Law Finalization Process":
        if name in {"Signed by Governor", "Filed with Secretary of State", "Chapter Number Assigned"}:
            return "Became Law"
        if name == "Transmitted to Governor":
            return "Transmitted to Governor"
        return "Passed By Legislature--Enrolling and Final Preparation Process"
    aliases = {
        "Drafting": "In Drafting Process",
        "First Chamber Committee Process": "In First House Committee--Nontabled",
        "Second Chamber Committee Process": "In Second House Committee--Nontabled",
        "First Chamber 2nd Reading Process": "In First House--Out of Committee",
        "Second Chamber 2nd Reading Process": "In Second House--Out of Committee",
        "First Chamber 3rd Reading Process": "In First House--Through 2nd Reading",
        "Second Chamber 3rd Reading Process": "In Second House--Through 2nd Reading",
        "Conference or Free Conference Committee Process": "In Conference or Free Conference Committee Process",
        "Governor's Amendment Process": "In Process to Consider Governor's Proposed Amendments or Line Item Veto",
    }
    key = aliases.get(category, category)
    if category and category.startswith(("First Chamber", "Second Chamber")):
        house = "First" if category.startswith("First") else "Second"
        if name in {"Introduced", "First Reading"} and house == "First":
            return "In First House--Introduced"
        if name in {"2nd Reading Passed", "2nd Reading Concurred", "2nd Reading Passed as Amended",
                    "2nd Reading Concurred as Amended"}:
            return f"In {house} House--Through 2nd Reading"
        if name in {"3rd Reading Passed", "3rd Reading Concurred"}:
            return f"In {house} House--Through 3rd Reading"
        if name == "3rd Reading Failed":
            return "Probably Dead"
    return key
