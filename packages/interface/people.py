from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from packages.interface.acquire import DEFAULT_STATE, atomic_write_json
from packages.interface.montana import MontanaLegislatureClient


def legislator_lookup(legislators: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup = {}
    for legislator in legislators:
        legislator_id = legislator.get("id")
        if legislator_id is None:
            continue
        first_name = legislator.get("firstName") or ""
        last_name = legislator.get("lastName") or ""
        lookup[str(legislator_id)] = {
            "id": legislator_id,
            "firstName": first_name,
            "lastName": last_name,
            "name": f"{first_name} {last_name}".strip(),
            "party": (legislator.get("politicalParty") or {}).get("code"),
            "district": legislator.get("district"),
            "chamber": legislator.get("chamber"),
        }
    return lookup


def acquire_legislators(state_root: Path = DEFAULT_STATE) -> dict[str, Any]:
    client = MontanaLegislatureClient(state_root / "http")
    legislators, changed = client.fetch_legislators()
    if not isinstance(legislators, list):
        raise ValueError("legislators response must be an array")

    output = state_root / "legislators"
    atomic_write_json(output / "list.json", legislators)
    atomic_write_json(output / "lookup.json", legislator_lookup(legislators))
    return {
        "legislators": len(legislators),
        "sourceChanged": changed,
        "stateRoot": str(output),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquire Montana Legislature legislators")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    arguments = parser.parse_args()

    summary = acquire_legislators(arguments.state)
    changed = "changed" if summary["sourceChanged"] else "unchanged"
    print(f"Acquired {summary['legislators']} legislators ({changed})")
    print(f"Legislator state: {summary['stateRoot']}")


if __name__ == "__main__":
    main()
