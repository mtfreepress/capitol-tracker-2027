from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT = ROOT / ".artifacts" / "pipeline-report.json"


@dataclass(frozen=True)
class Phase:
    name: str
    command: tuple[str, ...]


def build_phases(
    *,
    acquire_state: bool,
    refresh_legacy_normalized_data: bool,
) -> list[Phase]:
    phases = []
    if acquire_state:
        phases.append(
            Phase(
                "Acquire Montana API source snapshot",
                (sys.executable, "-m", "packages.interface.acquire", "--no-parity"),
            )
        )
        phases.append(
            Phase(
                "Acquire Montana API legislator source",
                (sys.executable, "-m", "packages.interface.people"),
            )
        )
        phases.append(
            Phase(
                "Acquire Montana API vote source",
                (sys.executable, "-m", "packages.interface.votes"),
            )
        )
    if refresh_legacy_normalized_data:
        phases.append(
            Phase(
                "Refresh legacy normalized UI data",
                (sys.executable, "-m", "packages.interface.legacy_normalized"),
            )
        )
    phases.extend(
        (
            Phase(
                "Report local source coverage",
                (sys.executable, "-m", "packages.data.source_inventory"),
            ),
            Phase(
                "Compare local action normalization",
                (sys.executable, "-m", "packages.data.action_normalizer"),
            ),
            Phase(
                "Build generated local actions",
                (sys.executable, "-m", "packages.data.generated_actions"),
            ),
            Phase(
                "Build generated calendar",
                (sys.executable, "-m", "packages.data.generated_calendar"),
            ),
            Phase(
                "Build generated bill preview",
                (sys.executable, "-m", "packages.data.generated_bills"),
            ),
            Phase(
                "Build generated article page data",
                (sys.executable, "-m", "packages.data.generated_articles"),
            ),
            Phase(
                "Build generated governor page data",
                (sys.executable, "-m", "packages.data.generated_governor"),
            ),
            Phase(
                "Build generated chamber page data",
                (sys.executable, "-m", "packages.data.generated_chambers"),
            ),
            Phase(
                "Build generated static page data",
                (sys.executable, "-m", "packages.data.generated_static_pages"),
            ),
            Phase(
                "Build generated committee collection preview",
                (sys.executable, "-m", "packages.data.generated_committees"),
            ),
            Phase(
                "Build generated vote analysis",
                (sys.executable, "-m", "packages.data.generated_vote_analysis"),
            ),
            Phase(
                "Build generated lawmaker collection preview",
                (sys.executable, "-m", "packages.data.generated_lawmakers"),
            ),
            Phase(
                "Report vote coverage",
                (sys.executable, "-m", "packages.data.vote_inventory"),
            ),
            Phase(
                "Build compact runtime indexes",
                ("node", "scripts/generate-runtime-indexes.mjs"),
            ),
            Phase(
                "Build document indexes",
                ("node", "scripts/generate-document-index.mjs"),
            ),
            Phase(
                "Validate normalized UI inputs",
                (sys.executable, "-m", "packages.data.normalized"),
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


def write_report(report_path: Path, report: dict[str, object]) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def run_pipeline(
    *,
    acquire_state: bool,
    refresh_legacy_normalized_data: bool,
    report_path: Path = DEFAULT_REPORT,
) -> None:
    started = monotonic()
    phases = build_phases(
        acquire_state=acquire_state,
        refresh_legacy_normalized_data=refresh_legacy_normalized_data,
    )
    report: dict[str, object] = {
        "phases": [],
        "acquiredState": acquire_state,
        "refreshedLegacyNormalizedData": refresh_legacy_normalized_data,
    }

    for position, phase in enumerate(phases, start=1):
        phase_started = monotonic()
        print(f"\n[{position}/{len(phases)}] {phase.name}", flush=True)
        subprocess.run(phase.command, cwd=ROOT, check=True)
        elapsed = monotonic() - phase_started
        print(f"Completed in {elapsed:.1f}s", flush=True)
        report["phases"].append(
            {
                "name": phase.name,
                "command": list(phase.command),
                "seconds": round(elapsed, 3),
            }
        )

    total = monotonic() - started
    report["seconds"] = round(total, 3)
    write_report(report_path, report)
    print(f"\nLocal data update completed in {total:.1f}s")
    print(f"Pipeline report: {display_path(report_path)}")
    print("Start the site with: npm run dev")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Acquire, prepare, and validate data for local Capitol Tracker development"
    )
    parser.add_argument(
        "--skip-acquire",
        action="store_true",
        help="Use existing local data; equivalent to --skip-state-acquire --skip-legacy-refresh",
    )
    parser.add_argument(
        "--skip-state-acquire",
        action="store_true",
        help="Do not fetch a Montana API source snapshot into packages/interface/state",
    )
    parser.add_argument(
        "--skip-legacy-refresh",
        action="store_true",
        help="Do not refresh src/data from the legacy normalized data bridge",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Write a JSON timing report for CI summaries and handoff diagnostics",
    )
    arguments = parser.parse_args()
    run_pipeline(
        acquire_state=not (arguments.skip_acquire or arguments.skip_state_acquire),
        refresh_legacy_normalized_data=not (
            arguments.skip_acquire or arguments.skip_legacy_refresh
        ),
        report_path=arguments.report,
    )


if __name__ == "__main__":
    main()
