"""Build 2027 district results from the last election for each seat."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
PARTIES = {"DEM": "D", "REP": "R", "LIB": "L", "IND": "I", "GRN": "G", "NON": "N"}
RACE = re.compile(r"STATE (REPRESENTATIVE|SENATOR) DISTRICT (\d+)")
DISTRICT = re.compile(r"(HD|SD)\s+(\d+)")
REQUIRED = {"County ID", "County", "Precinct", "Race", "District", "Party", "Votes", "Full Name On Ballot"}


def district_key(value):
    match = DISTRICT.fullmatch(value.strip())
    if not match:
        raise ValueError(f"Invalid legislative district: {value!r}")
    chamber, number = match[1], int(match[2])
    if not 1 <= number <= (100 if chamber == "HD" else 50):
        raise ValueError(f"District out of range: {value!r}")
    return f"{chamber} {number}"


def read_canvass(path):
    totals = defaultdict(Counter)
    seen = set()
    rows = legislative_rows = 0
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not REQUIRED <= set(reader.fieldnames or []):
            raise ValueError(f"Canvass missing columns: {sorted(REQUIRED - set(reader.fieldnames or []))}")
        for line, row in enumerate(reader, 2):
            rows += 1
            label = row["Race"].strip()
            match = RACE.fullmatch(label)
            if not match:
                if label.startswith(("STATE REPRESENTATIVE", "STATE SENATOR")):
                    raise ValueError(f"Line {line}: unrecognized legislative race {label!r}")
                continue
            key = district_key(row["District"])
            expected = f"{'HD' if match[1] == 'REPRESENTATIVE' else 'SD'} {int(match[2])}"
            if key != expected:
                raise ValueError(f"Line {line}: race/district mismatch: {label}, {key}")
            party = PARTIES.get(row["Party"].strip())
            name = " ".join(row["Full Name On Ballot"].split())
            if not party or not name or not row["County ID"].strip() or not row["County"].strip() or not row["Precinct"].strip():
                raise ValueError(f"Line {line}: missing candidate/precinct or unsupported party")
            value = row["Votes"].strip()
            if not re.fullmatch(r"\d+", value):
                raise ValueError(f"Line {line}: invalid vote count {value!r}")
            identity = (row["County ID"].strip(), row["Precinct"].strip(), key, name, party)
            if identity in seen:
                raise ValueError(f"Line {line}: duplicate candidate/precinct row: {identity}")
            seen.add(identity)
            totals[key][(name, party)] += int(value)
            legislative_rows += 1
    return totals, {"rawRows": rows, "legislativeRows": legislative_rows}


def read_results(path, *, precincts=False, senate_only=False):
    """Read the SOS interface precinct export or legislative district totals."""
    totals = defaultdict(Counter)
    seen = set()
    parties = {"Democrat": "D", "Republican": "R", "Independent": "I", "Libertarian": "L"}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"party", "candidate", "votes"} | (
            {"type", "race", "key", "election"} if precincts else {"district"})
        if not required <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: missing election columns")
        for line, row in enumerate(reader, 2):
            if precincts:
                if row["election"] != "2026-gen":
                    raise ValueError(f"{path}:{line}: wrong election")
                if row["type"] != "legislative":
                    continue
            key = district_key(row["race" if precincts else "district"].replace("-", " "))
            if senate_only and key.startswith("HD"):
                continue
            name = " ".join(row["candidate"].split())
            party = parties.get(row["party"])
            precinct = row["key"].strip() if precincts else None
            if not name or not party or (precincts and not precinct) or not row["votes"].isdigit():
                raise ValueError(f"{path}:{line}: invalid candidate, party, precinct or votes")
            identity = key, precinct, name, party
            if identity in seen:
                raise ValueError(f"{path}:{line}: duplicate result {identity}")
            seen.add(identity)
            totals[key][name, party] += int(row["votes"])
    return totals


def candidates_for(votes):
    total = sum(votes.values())
    if not total:
        raise ValueError("Election race has no votes")
    return [{"name": name, "party": party, "votes": count, "percent": count / total}
            for (name, party), count in sorted(votes.items(), key=lambda item: (-item[1], item[0]))]


def primary_candidates(votes):
    # Each party runs a separate primary in the district.
    counts = Counter()
    for (_, party), count in votes.items():
        counts[party] += count
    candidates = candidates_for(votes)
    for candidate in candidates:
        total = counts[candidate["party"]]
        if not total:
            raise ValueError("Party primary has no votes")
        candidate["percent"] = candidate["votes"] / total
    return candidates


def build_districts(raw, geographies, *, precincts, primary, holdover_general, holdover_primary, governor_districts):
    canvass, report = read_canvass(raw)
    totals = read_results(precincts, precincts=True)
    holdovers = read_results(holdover_general, senate_only=True)
    primaries = read_results(primary)
    previous_primaries = read_results(holdover_primary, senate_only=True)
    # These districts share the 2024–2033 boundaries. Preserve the original
    # split-precinct allocations and rounding from the 2025 tracker.
    archived = json.loads(governor_districts.read_text())
    governors = {d["key"]: d["gen_elex"]["gov"] for d in archived}
    with geographies.open(encoding="utf-8-sig", newline="") as source:
        geography = list(csv.DictReader(source))
    keys = [district_key(row["district"]) for row in geography]
    complete = {f"HD {n}" for n in range(1, 101)} | {f"SD {n}" for n in range(1, 51)}
    if len(keys) != 150 or set(keys) != complete:
        raise ValueError("District geographies must contain each of the 150 districts exactly once")
    expected = set()
    for key, row in zip(keys, geography):
        if row["in_cycle_2024_election"] not in {"yes", "no"}:
            raise ValueError(f"{key}: invalid cycle metadata")
        # Current decade's 2024 Senate cycle is the complement of 2026.
        if key.startswith("HD") or row["in_cycle_2024_election"] == "no":
            expected.add(key)
    missing, unexpected = expected - totals.keys(), totals.keys() - expected
    if missing or unexpected:
        raise ValueError(f"2026 race coverage mismatch; missing={sorted(missing)}, unexpected={sorted(unexpected)}")
    if totals != canvass:
        raise ValueError("2026 precinct candidate totals differ from the final canvass")
    previous = complete - expected
    if set(holdovers) != previous or set(previous_primaries) != previous:
        raise ValueError("2024 Senate results must cover exactly the holdover districts")
    if set(primaries) != expected:
        raise ValueError("2026 primary coverage must match the general election districts")
    primaries.update(previous_primaries)
    if len(archived) != len(complete) or set(governors) != complete or not all(governors.values()):
        raise ValueError("2024 governor results must cover all 150 districts")
    output = []
    for key, row in zip(keys, geography):
        chamber, number = key.split(); number = int(number)
        year = "2024" if key in previous else "2026"
        candidates = candidates_for(holdovers[key] if key in previous else totals[key])
        primary_rows = primary_candidates(primaries[key])
        winning_party = candidates[0]["party"]
        if winning_party in {"R", "D"} and not any(c["party"] == winning_party for c in primary_rows):
            raise ValueError(f"{key}: missing primary results for the winning party")
        related = [f"SD {(number + 1) // 2}"] if chamber == "HD" else [f"HD {2 * number - 1}", f"HD {2 * number}"]
        output.append({"key": key, "topology": {"type": chamber.lower(), "related": related},
                       "locale_description": row["locale"], "region": row["region"], "counties": row["counties"],
                       "area": None, "pop_2010": None, "ai_pop_2010": None,
                       "last_election": year,
                       "results_year": year, "pri_elex": {"leg": primary_rows},
                       "gen_elex": {"leg": candidates, "gov": governors[key]}})
    report.update(schemaVersion=1, electionYear=2026, electionType="general", districts=len(output),
                  houseRaces=sum(k.startswith("HD") for k in totals), senateRaces=sum(k.startswith("SD") for k in totals),
                  houseVotes=sum(sum(v.values()) for k, v in totals.items() if k.startswith("HD")),
                  senateVotes=sum(sum(v.values()) for k, v in totals.items() if k.startswith("SD")),
                  districtsWithoutSelectedYearResults=sorted(complete - totals.keys()),
                  holdoverYear=2024, holdoverSenateRaces=len(holdovers),
                  holdoverSenateVotes=sum(sum(v.values()) for v in holdovers.values()),
                  primaryResultsIncluded=True, primaryYears=[2024, 2026], historicalResultsIncluded=True,
                  districtsWithPrimaryResults=len(primaries), governorYear=2024,
                  districtsWithGovernorResults=len(governors),
                  districtsWithGeneralResults=len(output),
                  sources={str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name:
                           hashlib.sha256(path.read_bytes()).hexdigest() for path in (raw, geographies, precincts, primary, holdover_general, holdover_primary, governor_districts)})
    return output, report


def review_roster(roster, districts):
    by_key = {d["key"]: d["gen_elex"]["leg"] for d in districts}
    mismatches = []
    checked = 0
    for person in roster:
        if person.get("active") is False:
            continue
        key = district_key(person["district"])
        if not by_key.get(key):
            raise ValueError(f"{key}: missing election results for {person['name']}")
        checked += 1
        winner = by_key[key][0]
        # Ballots can omit middle names, hyphens and apostrophes.
        ballot = re.sub("[^A-Z]", "", winner["name"].upper())
        parts = person["name"].upper().split()
        if person["party"] != winner["party"] or any(
                re.sub("[^A-Z]", "", part) not in ballot for part in (parts[0], parts[-1])):
            # Appointments and name changes need review, not a different district's results.
            mismatches.append({"district": key, "member": person["name"], "winner": winner["name"]})
    return {"membersWithResults": checked, "winnerDifferences": mismatches}


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        json.dump(data, temporary, indent=2, ensure_ascii=False, allow_nan=False)
        temporary.write("\n")
        name = temporary.name
    Path(name).replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/election-inputs-report.json")
    args = parser.parse_args()
    config = load_session_config(args.session_config)
    files = config.input_files
    if config.session_year != 2027:
        raise ValueError("Election import requires the 2027 session profile")
    districts, report = build_districts(
        files["electionCanvass"], files["districtGeographies"], precincts=files["electionResults"],
        primary=files["primaryResults"], governor_districts=files["governorDistricts"],
        holdover_general=files["holdoverResults"], holdover_primary=files["holdoverPrimary"])
    if files["lawmakerRoster"].is_file():
        roster = json.loads(files["lawmakerRoster"].read_text())
        report["rosterReview"] = review_roster(roster, districts)
    atomic_json(config.input_files["districts"], districts)
    atomic_json(args.report, report)
    print(f"Imported {report['houseRaces']} House and {report['senateRaces']} Senate races from 2026, plus {report['holdoverSenateRaces']} Senate holdovers from 2024")


if __name__ == "__main__":
    main()
