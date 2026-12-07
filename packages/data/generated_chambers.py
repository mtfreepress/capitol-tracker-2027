from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

from packages.data.release import canonical_json

from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ANNOTATIONS = configured_input("pageAnnotations", default=ROOT / "inputs/annotations/pages")
DEFAULT_ROSTER = configured_input("officialRoster")
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "pages"

PARTY_LABELS = {
    "Democrat": "D",
    "Democratic": "D",
    "Republican": "R",
    "Independent": "I",
}

CHAMBER_ROLES = {
    "house": (
        ("Speaker of the House", "Speaker of the House"),
        ("Majority Leader", "House Majority Leader"),
        ("Minority Leader", "House Minority Leader"),
    ),
    "senate": (
        ("President of the Senate", "Senate President"),
        ("Majority Leader", "Senate Majority Leader"),
        ("Minority Leader", "Senate Minority Leader"),
    ),
}


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def lawmaker_key(first_name: str, last_name: str) -> str:
    return f"{first_name.strip()}-{last_name.strip()}".replace(" ", "-")


def lawmaker_name(record: dict[str, str]) -> str:
    display = (record.get("Display Name") or "").strip()
    if display:
        return display
    return f"{(record.get('First Name') or '').strip()} {(record.get('Last Name') or '').strip()}".strip()


def normalize_party(value: str | None) -> str | None:
    if not value:
        return None
    return PARTY_LABELS.get(value, value[:1].upper())


def leader_record(record: dict[str, str], *, role: str) -> dict[str, str | None]:
    first_name = record.get("First Name") or ""
    last_name = record.get("Last Name") or ""
    return {
        "role": role,
        "key": lawmaker_key(first_name, last_name),
        "name": lawmaker_name(record),
        "party": normalize_party(record.get("Party")),
        "locale": (record.get("City") or "").strip() or None,
    }


def read_roster(path: Path = DEFAULT_ROSTER) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def chamber_leadership(
    roster: list[dict[str, str]],
    *,
    chamber: str,
) -> list[dict[str, str | None]]:
    roles = CHAMBER_ROLES[chamber]
    leaders: list[dict[str, str | None]] = []
    for source_title, display_title in roles:
        match = next(
            (
                record
                for record in roster
                if (record.get("Chamber") or "").strip().lower() == chamber
                and (record.get("Title") or "").strip() == source_title
            ),
            None,
        )
        if match:
            leaders.append(leader_record(match, role=display_title))
    return leaders


def build_chamber_page(
    *,
    chamber: str,
    annotations: Path = DEFAULT_ANNOTATIONS,
    roster: Path = DEFAULT_ROSTER,
) -> dict[str, Any]:
    return {
        "text": (annotations / f"{chamber}.md").read_text(encoding="utf-8").strip(),
        "leadership": chamber_leadership(read_roster(roster), chamber=chamber),
    }


def build_generated_chambers(
    *,
    annotations: Path = DEFAULT_ANNOTATIONS,
    roster: Path = DEFAULT_ROSTER,
    output: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    pages = {
        chamber: build_chamber_page(chamber=chamber, annotations=annotations, roster=roster)
        for chamber in ("house", "senate")
    }
    for chamber, page in pages.items():
        write_json(output / f"{chamber}.json", page)
    return {
        "output": str(output),
        "houseLeadership": len(pages["house"]["leadership"]),
        "senateLeadership": len(pages["senate"]["leadership"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived chamber summary page data")
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    summary = build_generated_chambers(
        annotations=arguments.annotations,
        roster=arguments.roster,
        output=arguments.output,
    )
    print(
        "Generated chamber page data: "
        f"{summary['houseLeadership']} House leaders; "
        f"{summary['senateLeadership']} Senate leaders"
    )
    print(f"Chamber page data: {summary['output']}")


if __name__ == "__main__":
    main()
