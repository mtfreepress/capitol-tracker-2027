from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def compare_records(
    legacy: list[dict[str, Any]],
    release_dir: Path,
    entity: str,
    fields: tuple[str, ...],
) -> list[str]:
    errors: list[str] = []
    for old in legacy:
        path = release_dir / "data" / entity / f"{old['key']}.json"
        if not path.exists():
            errors.append(f"missing {entity} record: {old['key']}")
            continue
        new = load(path)
        for field in fields:
            if old.get(field) != new.get(field):
                errors.append(f"{entity}/{old['key']} differs at {field}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a legacy UI-data smoke comparison against a generated release"
    )
    parser.add_argument("--legacy", type=Path, default=ROOT / "src/data")
    parser.add_argument("--artifacts", type=Path, default=ROOT / ".artifacts")
    arguments = parser.parse_args()

    pointer = load(arguments.artifacts / "current.json")
    release = arguments.artifacts / "releases" / pointer["releaseId"]
    errors = []
    errors.extend(
        compare_records(
            load(arguments.legacy / "bills.json"),
            release,
            "bills",
            ("identifier", "title", "type"),
        )
    )
    errors.extend(
        compare_records(
            load(arguments.legacy / "lawmakers.json"),
            release,
            "lawmakers",
            ("name", "party", "chamber", "district"),
        )
    )
    errors.extend(
        compare_records(
            load(arguments.legacy / "committees.json"),
            release,
            "committees",
            ("chamber",),
        )
    )

    if errors:
        for error in errors[:100]:
            print(f"ERROR: {error}")
        print(f"{len(errors)} legacy smoke-check errors")
        raise SystemExit(1)
    print("Legacy/release smoke check passed")


if __name__ == "__main__":
    main()
