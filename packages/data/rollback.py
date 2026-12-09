"""Restore the previous validated local data release. Does not deploy."""
import argparse
from pathlib import Path

from packages.data.release import DEFAULT_OUTPUT, promote_release, read_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    previous = read_json(arguments.artifacts / "previous.json")
    manifest = promote_release(arguments.artifacts, previous["releaseId"])
    print(f"Restored local release {manifest['releaseId']}; rebuild the static site to render it")


if __name__ == "__main__":
    main()
