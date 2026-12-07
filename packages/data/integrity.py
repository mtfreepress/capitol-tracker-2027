"""Relationships that must hold across the canonical release's read models."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_'-]*\Z")
OPTIONS = {"Y", "N", "A", "E", "O"}


def bill_token(value) -> str:
    return re.sub(r"[\s-]", "", value).upper() if isinstance(value, str) else ""


def validate_relationships(root: Path) -> list[str]:
    errors = []

    def read(relative):
        try:
            return json.loads((root / relative).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            errors.append(f"{relative}: {error}")
            return None

    def array(value, label):
        if not isinstance(value, list):
            errors.append(f"{label}: expected array")
            return []
        return value

    def objects(value, label):
        for row in array(value, label):
            if isinstance(row, dict):
                yield row
            else:
                errors.append(f"{label}: expected object")

    collections = {}
    details = {}
    for entity in ("bills", "lawmakers", "committees"):
        rows = read(f"data/collections/{entity}.json")
        if not isinstance(rows, list) or not rows:
            errors.append(f"{entity} collection must be a nonempty array")
            rows = []
        by_key = {}
        entity_details = {}
        for row in rows:
            key = row.get("key") if isinstance(row, dict) else None
            if not isinstance(key, str) or not KEY.fullmatch(key):
                errors.append(f"{entity} collection has invalid key: {key!r}")
                continue
            if key in by_key:
                errors.append(f"duplicate {entity} key: {key}")
            by_key[key] = row
            detail = read(f"data/{entity}/{key}.json")
            if not isinstance(detail, dict):
                errors.append(f"{entity}/{key}: missing detail object")
                continue
            expected = {field: value for field, value in detail.items() if entity != "bills" or field != "actions"}
            if expected != row:
                errors.append(f"{entity}/{key}: collection and detail disagree")
            entity_details[key] = detail
        actual = {path.stem for path in (root / "data" / entity).glob("*.json")}
        if actual != set(by_key):
            errors.append(f"{entity}: collection keys and detail routes disagree")
        indexed_keys = []
        for row in objects(read(f"data/indexes/{entity}.json"), f"{entity} search index"):
            key = row.get("key")
            canonical = by_key.get(key) if isinstance(key, str) else None
            if canonical is None:
                errors.append(f"{entity} search index: unknown key {key!r}")
                continue
            indexed_keys.append(key)
            if any(canonical.get(field) != value for field, value in row.items()):
                errors.append(f"{entity}/{key}: search index and collection disagree")
        if len(indexed_keys) != len(set(indexed_keys)) or set(indexed_keys) != set(by_key):
            errors.append(f"{entity}: search index keys and collection disagree")
        collections[entity] = by_key
        details[entity] = entity_details

    bills = collections["bills"]
    lawmakers = collections["lawmakers"]
    committees = collections["committees"]
    people = {}
    for key, row in lawmakers.items():
        name = row.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"lawmakers/{key}: invalid name")
            continue
        people[name] = row
    if len(people) != len(lawmakers):
        errors.append("duplicate lawmaker names make voter identities ambiguous")
    identifiers = {bill_token(row.get("identifier")): row for row in bills.values()}
    if len(identifiers) != len(bills):
        errors.append("duplicate bill identifiers")

    def check_bill(reference, label):
        token = bill_token(reference)
        if token not in identifiers:
            errors.append(f"{label}: unknown bill {reference!r}")
            return None
        return identifiers[token]

    def check_person(name, label):
        if not isinstance(name, str) or name not in people:
            errors.append(f"{label}: unknown lawmaker {name!r}")

    for key, bill in bills.items():
        if bill_token(key) != bill_token(bill.get("identifier")):
            errors.append(f"bills/{key}: identifier does not match route")
        sponsor = bill.get("sponsor")
        if sponsor:
            if isinstance(sponsor, dict):
                check_person(sponsor.get("name"), f"bills/{key} sponsor")
            else:
                errors.append(f"bills/{key}: invalid sponsor object")

    for key, committee in committees.items():
        for member in objects(committee.get("members", []), f"committees/{key} members"):
            check_person(member.get("name"), f"committees/{key} member")
        for reference in array(committee.get("bills", []), f"committees/{key} bills"):
            check_bill(reference, f"committees/{key}")

    for key, person in lawmakers.items():
        summary = person.get("votingSummary")
        if summary is not None and (not isinstance(summary, dict) or summary.get("name") != person.get("name")):
            errors.append(f"lawmakers/{key}: voting summary belongs to a different lawmaker")
        for membership in objects(person.get("committees", []), f"lawmakers/{key} committees"):
            if not isinstance(membership.get("key"), str) or membership["key"] not in committees:
                errors.append(f"lawmakers/{key}: unknown committee {membership.get('key')!r}")
        for sponsored in objects(person.get("sponsoredBills", []), f"lawmakers/{key} sponsoredBills"):
            bill = check_bill(sponsored.get("identifier"), f"lawmakers/{key} sponsorship")
            if bill and isinstance(bill.get("sponsor"), dict) and bill["sponsor"].get("name") != person.get("name"):
                errors.append(f"lawmakers/{key}: sponsorship disagrees with bill {bill['key']}")
        for vote in objects(person.get("keyBillVotes", []), f"lawmakers/{key} keyBillVotes"):
            check_bill(vote.get("identifier"), f"lawmakers/{key} key vote")
            if not isinstance(vote.get("lawmakerVote"), str) or vote["lawmakerVote"] not in OPTIONS:
                errors.append(f"lawmakers/{key}: invalid key-bill vote option")

    actions = {}
    for key, bill in details["bills"].items():
        for action in array(bill.get("actions"), f"bills/{key} actions"):
            if not isinstance(action, dict):
                continue  # The shape validator reports this separately.
            action_id = action.get("id")
            label = f"bills/{key} action {action_id!r}"
            if not isinstance(action_id, str) or not KEY.fullmatch(action_id):
                errors.append(f"{label}: invalid action ID")
                continue
            if action_id in actions:
                errors.append(f"{label}: duplicate action ID")
            actions[action_id] = action
            if bill_token(action.get("bill")) != bill_token(bill.get("identifier")):
                errors.append(f"{label}: action belongs to a different bill")
            vote = action.get("vote")
            if not isinstance(vote, dict):
                continue
            if vote.get("action") != action_id or bill_token(vote.get("bill")) != bill_token(bill.get("identifier")):
                errors.append(f"{label}: vote/action references disagree")
            ballots = vote.get("votes")
            if not isinstance(ballots, list):
                continue
            names = set()
            counts = {"count": Counter(), "gopCount": Counter(), "demCount": Counter()}
            for ballot in ballots:
                if not isinstance(ballot, dict):
                    errors.append(f"{label}: invalid ballot object")
                    continue
                name, option = ballot.get("name"), ballot.get("option")
                check_person(name, label)
                if not isinstance(name, str):
                    continue
                if name in names:
                    errors.append(f"{label}: duplicate voter {name!r}")
                names.add(name)
                if not isinstance(option, str) or option not in OPTIONS:
                    errors.append(f"{label}: invalid ballot option {option!r}")
                    continue
                counts["count"][option] += 1
                party = ballot.get("party")
                party_group = {"R": "gopCount", "D": "demCount"}.get(party) if isinstance(party, str) else None
                if party_group:
                    counts[party_group][option] += 1
            for group, actual in counts.items():
                declared = vote.get(group)
                if not isinstance(declared, dict) or not {"Y", "N"}.issubset(declared):
                    errors.append(f"{label}: missing {group} yes/no totals")
                    continue
                for option, count in declared.items():
                    if option not in OPTIONS or type(count) is not int or count != actual[option]:
                        errors.append(f"{label}: {group}.{option} does not match ballots")

    calendar = read("data/calendar/index.json")
    if isinstance(calendar, dict):
        keys = array(calendar.get("dateKeys"), "calendar dateKeys")
        if any(not isinstance(key, str) or not KEY.fullmatch(key) for key in keys):
            errors.append("unsafe calendar key")
            keys = [key for key in keys if isinstance(key, str) and KEY.fullmatch(key)]
        actual = {path.stem for path in (root / "data/calendar/days").glob("*.json")}
        if len(keys) != len(set(keys)) or set(keys) != actual:
            errors.append("calendar date keys and day routes disagree")
        for key in keys:
            day = read(f"data/calendar/days/{key}.json")
            if not isinstance(day, dict):
                continue
            for reference in array(day.get("billsInvolved", []), f"calendar/{key} billsInvolved"):
                check_bill(reference, f"calendar/{key}")
            for group in ("hearings", "floorDebates", "finalVotes"):
                for event in objects(day.get(group, []), f"calendar/{key} {group}"):
                    data = event.get("data")
                    action_id = data.get("id") if isinstance(data, dict) else None
                    action = actions.get(action_id) if isinstance(action_id, str) else None
                    if not action or bill_token(data.get("bill")) != bill_token(action.get("bill")):
                        errors.append(f"calendar/{key}: unknown or mismatched action {action_id!r}")
                    elif event.get("vote") != action.get("vote"):
                        errors.append(f"calendar/{key}: vote disagrees with action {action_id}")

    document_path = root / "data/documents/index.json"
    if document_path.exists():
        documents = read("data/documents/index.json")
        for kind, by_bill in (documents.items() if isinstance(documents, dict) else []):
            if not isinstance(by_bill, dict):
                continue
            for reference, rows in by_bill.items():
                check_bill(reference, f"documents/{kind}")
                if not isinstance(rows, list):
                    errors.append(f"documents/{kind}/{reference}: expected document array")
                    continue
                for row in rows:
                    url = row.get("url") if isinstance(row, dict) else None
                    try:
                        parsed = urlsplit(url) if isinstance(url, str) else None
                    except ValueError:
                        parsed = None
                    path = unquote(parsed.path) if parsed else ""
                    if not parsed or parsed.scheme or parsed.netloc or not path.startswith("/") or ".." in path.split("/") or f"/{kind}/{reference}/" not in path or not path.lower().endswith(".pdf"):
                        errors.append(f"documents/{kind}/{reference}: invalid local PDF URL {url!r}")
    return errors
