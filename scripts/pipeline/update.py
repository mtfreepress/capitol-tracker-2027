from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Phase:
    name: str
    command: tuple[str, ...]


def build_phases(*, acquire: bool) -> list[Phase]:
    phases = []
    if acquire:
        phases.append(Phase("Acquire normalized source data", ("./refresh-inputs.sh",)))
    phases.extend(
        (
            Phase(
                "Build compact runtime indexes",
                ("node", "scripts/generate-runtime-indexes.mjs"),
            ),
            Phase(
                "Build document indexes",
                ("node", "scripts/generate-document-index.mjs"),
            ),
            Phase("Build immutable data release", (sys.executable, "-m", "packages.data.release")),
            Phase("Validate data release", (sys.executable, "-m", "packages.data.validate")),
            Phase(
                "Compare release with local UI data",
                (sys.executable, "scripts/pipeline/parity.py"),
            ),
        )
    )
    return phases


def run_pipeline(*, acquire: bool) -> None:
    started = monotonic()
    phases = build_phases(acquire=acquire)

    for position, phase in enumerate(phases, start=1):
        phase_started = monotonic()
        print(f"\n[{position}/{len(phases)}] {phase.name}", flush=True)
        subprocess.run(phase.command, cwd=ROOT, check=True)
        print(f"Completed in {monotonic() - phase_started:.1f}s", flush=True)

    print(f"\nLocal data update completed in {monotonic() - started:.1f}s")
    print("Start the site with: npm run dev")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Acquire, prepare, and validate data for local Capitol Tracker development"
    )
    parser.add_argument(
        "--skip-acquire",
        action="store_true",
        help="Use the existing src/data files instead of fetching remote data",
    )
    arguments = parser.parse_args()
    run_pipeline(acquire=not arguments.skip_acquire)


if __name__ == "__main__":
    main()
