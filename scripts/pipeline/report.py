from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PIPELINE_REPORT = ROOT / ".artifacts" / "pipeline-report.json"
DEFAULT_CURRENT_RELEASE = ROOT / ".artifacts" / "current.json"
DEFAULT_SOURCE_COVERAGE = ROOT / ".artifacts" / "source-coverage.json"
DEFAULT_BILL_PARITY = ROOT / ".artifacts" / "bill-parity.json"
DEFAULT_ACTION_PARITY = ROOT / ".artifacts" / "action-parity.json"
DEFAULT_VOTE_COVERAGE = ROOT / ".artifacts" / "vote-coverage.json"
DEFAULT_BUILD_REPORT = ROOT / ".artifacts" / "build-report.json"
DEFAULT_DEPLOY_REPORT = ROOT / ".artifacts" / "deploy-report.json"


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
    bill_parity: Path = DEFAULT_BILL_PARITY,
    action_parity: Path = DEFAULT_ACTION_PARITY,
    vote_coverage: Path = DEFAULT_VOTE_COVERAGE,
    build_report: Path = DEFAULT_BUILD_REPORT,
    deploy_report: Path = DEFAULT_DEPLOY_REPORT,
) -> str:
    pipeline = read_json(pipeline_report) or {}
    release = read_json(current_release) or {}
    coverage = read_json(source_coverage) or {}
    bills = read_json(bill_parity) or {}
    actions = read_json(action_parity) or {}
    votes = read_json(vote_coverage) or {}
    if pipeline.get("comparedLegacy") is False:
        coverage, bills, actions, votes = {}, {}, {}, {}
    build = read_json(build_report) or {}
    deploy = read_json(deploy_report) or {}
    release_id = release.get("releaseId", "n/a")
    release_root = (
        ROOT / ".artifacts" / "releases" / release_id
        if isinstance(release_id, str) and release_id != "n/a"
        else None
    )
    manifest = (
        read_json(release_root / "manifest.json")
        if release_root and (release_root / "manifest.json").exists()
        else {}
    )

    lines = [
        "### Capitol Tracker pipeline",
        "",
        f"- Release: `{release_id}`",
        f"- Pipeline status: {pipeline.get('status', 'n/a')}",
        f"- Legacy comparisons: {format_bool(pipeline.get('comparedLegacy'))}",
        f"- Pipeline time: {format_seconds(pipeline.get('seconds'))}",
        f"- State acquisition: {format_bool(pipeline.get('acquiredState'))}",
        (
            "- Legacy normalized-data bridge: "
            f"{format_bool(pipeline.get('refreshedLegacyNormalizedData'))}"
        ),
        f"- Current release artifact size: {format_bytes(directory_size(release_root) if release_root else None)}",
        f"- Static build size: {format_bytes(directory_size(ROOT / 'build'))}",
        f"- Static build: {build.get('status', 'n/a')} in {format_seconds(build.get('seconds'))}",
        f"- Deploy status: {deploy.get('status', 'n/a')}",
        f"- Changed deploy files: {deploy.get('changedFiles', 'n/a')} ({format_bytes(deploy.get('changedBytes'))})",
        f"- Deleted deploy files: {deploy.get('deletedFiles', 'n/a')}",
    ]
    source_http = pipeline.get("sourceHttp")
    if isinstance(source_http, dict):
        lines.extend([
            f"- Source JSON HTTP requests (including retries): {source_http.get('requests', 'n/a')}",
            f"- Source JSON downloaded: {format_bytes(source_http.get('downloadedBytes'))}",
            f"- Source JSON not-modified responses: {source_http.get('notModified', 'n/a')}",
            f"- Source JSON stale-cache fallbacks: {source_http.get('staleFallbacks', 'n/a')}",
        ])
    manifest_counts = manifest.get("counts") if isinstance(manifest, dict) else None
    if isinstance(manifest_counts, dict):
        lines.extend(
            [
                f"- Generated bill overlays in release: {manifest_counts.get('generatedBillOverlays', 'n/a')}",
                f"- Generated action files in release: {manifest_counts.get('generatedActionFiles', 'n/a')}",
            ]
        )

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

    bill_counts = bills.get("counts") if isinstance(bills, dict) else None
    if isinstance(bill_counts, dict):
        field_mismatches = bills.get("fieldMismatches") if isinstance(bills, dict) else None
        exact_fields = (
            sum(1 for count in field_mismatches.values() if count == 0)
            if isinstance(field_mismatches, dict)
            else "n/a"
        )
        total_fields = len(field_mismatches) if isinstance(field_mismatches, dict) else "n/a"
        lines.extend(
            [
                (
                    "- Bill preview parity: "
                    f"{bill_counts.get('billsCompared', 'n/a')} bills compared; "
                    f"{exact_fields}/{total_fields} generated fields match legacy exactly"
                ),
            ]
        )
        if isinstance(field_mismatches, dict) and field_mismatches:
            mismatches = ", ".join(
                f"{field}={count}"
                for field, count in sorted(field_mismatches.items())
                if count
            )
            if mismatches:
                lines.append(f"- Bill preview mismatch fields: {mismatches}")

    action_counts = actions.get("counts") if isinstance(actions, dict) else None
    if isinstance(action_counts, dict):
        mismatch_fields = actions.get("mismatchFields") if isinstance(actions, dict) else None
        lines.extend(
            [
                (
                    "- Action normalization signature matches: "
                    f"{action_counts.get('signatureMatches', 'n/a')}/"
                    f"{action_counts.get('billsCompared', 'n/a')} bills"
                ),
                (
                    "- Action count matches: "
                    f"{action_counts.get('countMatches', 'n/a')}/"
                    f"{action_counts.get('billsCompared', 'n/a')} bills"
                ),
                (
                    "- Action count-match/signature-mismatch bills: "
                    f"{action_counts.get('countMatchSignatureMismatches', 'n/a')}"
                ),
            ]
        )
        if isinstance(mismatch_fields, dict) and mismatch_fields:
            fields = ", ".join(
                f"{field}={count}" for field, count in sorted(mismatch_fields.items())
            )
            lines.append(f"- Action mismatch fields: {fields}")
        description_mismatches = (
            actions.get("descriptionMismatches") if isinstance(actions, dict) else None
        )
        if isinstance(description_mismatches, list) and description_mismatches:
            top_pairs = ", ".join(
                f"{item.get('pair')} ({item.get('count')})"
                for item in description_mismatches[:5]
                if isinstance(item, dict)
            )
            lines.append(f"- Top action description mismatches: {top_pairs}")
        count_differences = actions.get("countDifferences") if isinstance(actions, dict) else None
        if isinstance(count_differences, list) and count_differences:
            top_differences = ", ".join(
                f"{item.get('difference')}={item.get('bills')}"
                for item in count_differences[:5]
                if isinstance(item, dict)
            )
            lines.append(f"- Action count difference distribution: {top_differences}")
        vote_sources = actions.get("voteSources") if isinstance(actions, dict) else None
        if isinstance(vote_sources, dict):
            lines.append(
                "- Vote source status-ID matches: "
                f"{vote_sources.get('sourceStatusIdMatches', 'n/a')}/"
                f"{vote_sources.get('billsWithLegacyVotes', 'n/a')} bills with legacy votes"
            )

    legacy_votes = votes.get("legacy") if isinstance(votes, dict) else None
    acquired_votes = votes.get("acquired") if isinstance(votes, dict) else None
    if isinstance(legacy_votes, dict) and isinstance(acquired_votes, dict):
        lines.extend(
            [
                f"- Legacy vote-attached actions: {legacy_votes.get('voteActions', 'n/a')}",
                (
                    "- Acquired vote records: "
                    f"{acquired_votes.get('voteRecords', 'n/a')} "
                    f"across {acquired_votes.get('files', 'n/a')} bill files"
                ),
                (
                    "- Acquired executive actions with votes: "
                    f"{acquired_votes.get('executiveActionsWithVotes', 'n/a')} "
                    f"across {acquired_votes.get('executiveActionFiles', 'n/a')} bill files"
                ),
            ]
        )
        delta = votes.get("delta") if isinstance(votes, dict) else None
        if isinstance(delta, dict):
            lines.append(
                "- Bills with legacy vote actions but no local source vote records: "
                f"{delta.get('billsWithLegacyVotesNoSourceVoteRecords', 'n/a')}"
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
        for phase in phases:
            if isinstance(phase, dict) and phase.get("status") == "failed":
                lines.append(f"\nFailed phase: {phase.get('name', 'unknown')}")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a Markdown pipeline summary")
    parser.add_argument("--pipeline-report", type=Path, default=DEFAULT_PIPELINE_REPORT)
    parser.add_argument("--current-release", type=Path, default=DEFAULT_CURRENT_RELEASE)
    parser.add_argument("--source-coverage", type=Path, default=DEFAULT_SOURCE_COVERAGE)
    parser.add_argument("--bill-parity", type=Path, default=DEFAULT_BILL_PARITY)
    parser.add_argument("--action-parity", type=Path, default=DEFAULT_ACTION_PARITY)
    parser.add_argument("--vote-coverage", type=Path, default=DEFAULT_VOTE_COVERAGE)
    parser.add_argument("--build-report", type=Path, default=DEFAULT_BUILD_REPORT)
    parser.add_argument("--deploy-report", type=Path, default=DEFAULT_DEPLOY_REPORT)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()

    summary = build_summary(
        pipeline_report=arguments.pipeline_report,
        current_release=arguments.current_release,
        source_coverage=arguments.source_coverage,
        bill_parity=arguments.bill_parity,
        action_parity=arguments.action_parity,
        vote_coverage=arguments.vote_coverage,
        build_report=arguments.build_report,
        deploy_report=arguments.deploy_report,
    )
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(summary, encoding="utf-8")
    else:
        print(summary, end="")


if __name__ == "__main__":
    main()
