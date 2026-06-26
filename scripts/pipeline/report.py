from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PIPELINE_REPORT = ROOT / ".artifacts" / "pipeline-report.json"
DEFAULT_CURRENT_RELEASE = ROOT / ".artifacts" / "current.json"
DEFAULT_SOURCE_COVERAGE = ROOT / ".artifacts" / "source-coverage.json"


def read_json(path: Path) -> Any | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def format_seconds(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.1f}s"


def format_bytes(value: int | None) -> str:
    if value is None:
        return "n/a"
    units = ("B", "KiB", "MiB", "GiB")
    amount = float(value)
    unit = units[0]
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            break
        amount /= 1024
    if unit == "B":
        return f"{int(amount)} {unit}"
    return f"{amount:.1f} {unit}"


def format_bool(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "n/a"


def directory_size(path: Path) -> int | None:
    if not path.exists():
        return None
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def build_summary(
    *,
    pipeline_report: Path = DEFAULT_PIPELINE_REPORT,
    current_release: Path = DEFAULT_CURRENT_RELEASE,
    source_coverage: Path = DEFAULT_SOURCE_COVERAGE,
) -> str:
    pipeline = read_json(pipeline_report) or {}
    release = read_json(current_release) or {}
    coverage = read_json(source_coverage) or {}
    release_id = release.get("releaseId", "n/a")
    release_root = (
        ROOT / ".artifacts" / "releases" / release_id
        if isinstance(release_id, str) and release_id != "n/a"
        else None
    )

    lines = [
        "### Capitol Tracker pipeline",
        "",
        f"- Release: `{release_id}`",
        f"- Pipeline time: {format_seconds(pipeline.get('seconds'))}",
        f"- State acquisition: {format_bool(pipeline.get('acquiredState'))}",
        (
            "- Legacy normalized-data bridge: "
            f"{format_bool(pipeline.get('refreshedLegacyNormalizedData'))}"
        ),
        f"- Current release artifact size: {format_bytes(directory_size(release_root) if release_root else None)}",
        f"- Static build size: {format_bytes(directory_size(ROOT / 'build'))}",
    ]

    counts = coverage.get("counts") if isinstance(coverage, dict) else None
    if isinstance(counts, dict):
        lines.extend(
            [
                (
                    "- Source coverage: "
                    f"{counts.get('matchedBills', 'n/a')}/{counts.get('legacyBills', 'n/a')} "
                    "legacy bills matched to acquired state"
                ),
                f"- Missing legacy action files: {counts.get('missingLegacyActionFiles', 'n/a')}",
            ]
        )

    phases = pipeline.get("phases")
    if isinstance(phases, list) and phases:
        lines.extend(["", "| Phase | Time |", "| --- | ---: |"])
        for phase in phases:
            if not isinstance(phase, dict):
                continue
            lines.append(
                f"| {phase.get('name', 'unknown')} | "
                f"{format_seconds(phase.get('seconds'))} |"
            )

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a Markdown pipeline summary")
    parser.add_argument("--pipeline-report", type=Path, default=DEFAULT_PIPELINE_REPORT)
    parser.add_argument("--current-release", type=Path, default=DEFAULT_CURRENT_RELEASE)
    parser.add_argument("--source-coverage", type=Path, default=DEFAULT_SOURCE_COVERAGE)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()

    summary = build_summary(
        pipeline_report=arguments.pipeline_report,
        current_release=arguments.current_release,
        source_coverage=arguments.source_coverage,
    )
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(summary, encoding="utf-8")
    else:
        print(summary, end="")


if __name__ == "__main__":
    main()
