"""Import a selected final SOS canvass without reading other election years."""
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


def build_districts(raw, geographies, year=2026):
    if year != 2026:
        raise ValueError("This profile imports the 2026 general canvass only")
    totals, report = read_canvass(raw)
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
    output = []
    for key, row in zip(keys, geography):
        chamber, number = key.split(); number = int(number)
        votes = totals.get(key, {})
        total = sum(votes.values())
        if votes and total <= 0:
            raise ValueError(f"{key}: race has no votes")
        candidates = [{"name": name, "party": party, "votes": count, "percent": count / total}
                      for (name, party), count in sorted(votes.items(), key=lambda item: (-item[1], item[0]))]
        related = [f"SD {(number + 1) // 2}"] if chamber == "HD" else [f"HD {2 * number - 1}", f"HD {2 * number}"]
        output.append({"key": key, "topology": {"type": chamber.lower(), "related": related},
                       "locale_description": row["locale"], "region": row["region"], "counties": row["counties"],
                       "area": None, "pop_2010": None, "ai_pop_2010": None,
                       "last_election": str(year) if votes else "2024",
                       "results_year": str(year), "pri_elex": {"leg": []}, "gen_elex": {"leg": candidates}})
    report.update(schemaVersion=1, electionYear=year, electionType="general", districts=len(output),
                  houseRaces=sum(k.startswith("HD") for k in totals), senateRaces=sum(k.startswith("SD") for k in totals),
                  houseVotes=sum(sum(v.values()) for k, v in totals.items() if k.startswith("HD")),
                  senateVotes=sum(sum(v.values()) for k, v in totals.items() if k.startswith("SD")),
                  districtsWithoutSelectedYearResults=sorted(complete - totals.keys()),
                  primaryResultsIncluded=False, historicalResultsIncluded=False,
                  sources={str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name:
                           hashlib.sha256(path.read_bytes()).hexdigest() for path in (raw, geographies)})
    return output, report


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
    raw = config.input_files["electionResults"]
    if raw.name != "2026-general.csv":
        raise ValueError("Select the explicit 2026-general.csv source; older canvasses remain archived")
    if config.session_year != 2027:
        raise ValueError("2026 canvass import requires the 2027 session profile")
    districts, report = build_districts(raw, config.input_files["districtGeographies"])
    atomic_json(config.input_files["districts"], districts)
    atomic_json(args.report, report)
    print(f"Imported {report['houseRaces']} House and {report['senateRaces']} Senate races from the 2026 final canvass")


if __name__ == "__main__":
    main()
