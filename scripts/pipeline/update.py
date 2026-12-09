from __future__ import annotations

import argparse
import json
import os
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
    refresh_legacy_normalized_data: bool = False,
    compare_legacy: bool = False,
) -> list[Phase]:
    def module(name: str, *arguments: str) -> tuple[str, ...]:
        return (sys.executable, "-m", name, *arguments)

    phases = []
    configuration = json.loads((ROOT / "config/session.json").read_text())
    automated_inputs = configuration.get("automatedSessionInputs", False)
    if automated_inputs:
        phases.append(Phase("Prepare official session inputs", module("packages.interface.session_setup", *(() if acquire_state else ("--offline",)))))
    if acquire_state:
        phases.extend([
            Phase("Acquire Montana API source snapshot", module("packages.interface.acquire", "--no-parity")),
            *([] if automated_inputs else [Phase("Acquire Montana API legislator source", module("packages.interface.people"))]),
            Phase("Acquire Montana API vote source", module("packages.interface.votes", *(["--include-hearings", "--bulk"] if automated_inputs else []))),
            Phase("Acquire legislative documents", module("packages.interface.documents")),
        ])
    if refresh_legacy_normalized_data:
        phases.append(Phase("Refresh legacy normalized UI data", module("packages.interface.legacy_normalized")))
    phases.append(Phase("Validate source acquisition", module("packages.data.source_validate")))
    phases.append(Phase("Prune superseded HTTP cache blobs", (sys.executable, "scripts/pipeline/prune_cache.py")))
    phases.append(Phase("Validate source normalization vocabulary", module("packages.data.source_normalization")))
    # Alias creation must precede URL selection in bill normalization on both
    # fresh acquisition and restored/offline runs.
    phases.append(Phase("Build document indexes", ("node", "scripts/generate-document-index.mjs")))
    if "electionResults" in configuration.get("inputFiles", {}):
        phases.append(Phase("Import selected final election canvass", module("packages.data.election_results")))
    phases.append(Phase("Build normalized relationship repository", module("packages.data.relationships")))
    generators = [
        ("actions", "Build generated local actions", None),
        ("calendar", "Build generated calendar", "src/data/calendar.json"),
        ("bills", "Build generated bills", "src/data"),
        ("articles", "Build generated article page data", None),
        ("governor", "Build generated governor page data", None),
        ("chambers", "Build generated chamber page data", None),
        ("static_pages", "Build generated static page data", "src/data"),
        ("committees", "Build generated committee collection", "src/data/committees.json"),
        ("vote_analysis", "Build generated vote analysis", "src/data/lawmakers.json"),
        ("lawmakers", "Build generated lawmaker collection", "src/data/lawmakers.json"),
        ("header", "Build source-provenance header", None),
    ]
    for name, label, legacy in generators:
        arguments = ("--legacy", legacy) if compare_legacy and legacy else ()
        phases.append(Phase(label, module(f"packages.data.generated_{name}", *arguments)))
    phases.extend([
        Phase("Build and validate immutable data release", module("packages.data.release")),
        Phase("Validate data release", module("packages.data.validate")),
        Phase("Build compact runtime indexes", ("node", "scripts/generate-runtime-indexes.mjs")),
    ])
    if compare_legacy:
        phases.extend([
            Phase("Report local source coverage", module("packages.data.source_inventory")),
            Phase("Compare local action normalization", module("packages.data.action_normalizer")),
            Phase("Report vote coverage", module("packages.data.vote_inventory")),
            Phase("Compare release with local UI data", (sys.executable, "scripts/pipeline/parity.py")),
        ])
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
    refresh_legacy_normalized_data: bool = False,
    compare_legacy: bool = False,
    report_path: Path = DEFAULT_REPORT,
    reconcile: bool = False,
) -> None:
    if reconcile and not acquire_state:
        raise ValueError("Reconciliation requires live acquisition; remove --skip-acquire/--skip-state-acquire")
    started = monotonic()
    phases = build_phases(
        acquire_state=acquire_state,
        refresh_legacy_normalized_data=refresh_legacy_normalized_data,
        compare_legacy=compare_legacy,
    )
    report: dict[str, object] = {
        "status": "running",
        "phases": [],
        "acquiredState": acquire_state,
        "acquisitionMode": "reconcile" if reconcile else ("incremental" if acquire_state else "offline"),
        "refreshedLegacyNormalizedData": refresh_legacy_normalized_data,
        "comparedLegacy": compare_legacy,
    }
    metrics_path = report_path.resolve().with_suffix(".http.jsonl")
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text("", encoding="utf-8")
    environment = {
        **os.environ,
        "CAPITOL_HTTP_METRICS": str(metrics_path),
        "CAPITOL_ACQUISITION_MODE": "reconcile" if reconcile else "incremental",
    }
    environment.pop("CAPITOL_RELATIONSHIPS", None)
    write_report(report_path, report)
    try:
        for position, phase in enumerate(phases, start=1):
            phase_started = monotonic()
            print(f"\n[{position}/{len(phases)}] {phase.name}", flush=True)
            entry = {
                "name": phase.name,
                "command": list(phase.command),
                "status": "running",
            }
            report["phases"].append(entry)
            write_report(report_path, report)
            try:
                subprocess.run(phase.command, cwd=ROOT, check=True, env=environment)
                entry["status"] = "succeeded"
                if phase.name == "Build normalized relationship repository":
                    environment["CAPITOL_RELATIONSHIPS"] = str(ROOT / ".artifacts/relationships/model.sqlite")
            except BaseException as error:
                entry["status"] = "failed"
                entry["error"] = str(error)
                raise
            finally:
                entry["seconds"] = round(monotonic() - phase_started, 3)
            print(f"Completed in {entry['seconds']:.1f}s", flush=True)
        report["status"] = "succeeded"
    except BaseException:
        report["status"] = "failed"
        raise
    finally:
        metrics = {"requests": 0, "downloadedBytes": 0, "notModified": 0, "staleFallbacks": 0}
        for line in metrics_path.read_text(encoding="utf-8").splitlines():
            for key, value in json.loads(line).items():
                metrics[key] = metrics.get(key, 0) + value
        report["sourceHttp"] = metrics
        report["seconds"] = round(monotonic() - started, 3)
        write_report(report_path, report)

    total = monotonic() - started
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
        help="Use existing local source snapshots and documents without network acquisition",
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
    parser.add_argument("--compare-legacy", action="store_true", help="Run optional diagnostics against archived src/data")
    parser.add_argument("--refresh-legacy", action="store_true", help="Explicitly refresh the deprecated comparison archive")
    parser.add_argument(
        "--reconcile", action="store_true",
        help="Refetch all source JSON and selected PDFs, bypass HTTP validators and reject stale cache fallback",
    )
    arguments = parser.parse_args()
    if arguments.reconcile and (arguments.skip_acquire or arguments.skip_state_acquire):
        parser.error("--reconcile requires live acquisition")
    run_pipeline(
        acquire_state=not (arguments.skip_acquire or arguments.skip_state_acquire),
        refresh_legacy_normalized_data=arguments.refresh_legacy and not (
            arguments.skip_acquire or arguments.skip_legacy_refresh
        ),
        compare_legacy=arguments.compare_legacy,
        report_path=arguments.report,
        reconcile=arguments.reconcile,
    )


if __name__ == "__main__":
    main()
