from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any

from packages.data.generated_bills import read_yaml
from packages.data.release import canonical_json
from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BILL_ANNOTATIONS = configured_input("billAnnotations", default=ROOT / "inputs/annotations/bills")
DEFAULT_CONTACT = configured_input("contactText", default=ROOT / "inputs/annotations/components/about.md")
DEFAULT_PARTICIPATION = configured_input("participationText", default=ROOT / "inputs/annotations/pages/participation.md")
DEFAULT_PROCESS_NOTES = ROOT / "inputs" / "annotations" / "process-notes.yml"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "pages"
DEFAULT_REPORT = ROOT / ".artifacts" / "static-pages-parity.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def page_text(path: Path) -> dict[str, str]:
    return {"text": path.read_text(encoding="utf-8")}


def bill_category(annotation: dict[str, Any]) -> str | None:
    value = annotation.get("category") or annotation.get("billCategory")
    return value if isinstance(value, str) and value else None


def category_order(annotation: dict[str, Any]) -> Any:
    value = annotation.get("categoryOrder")
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value


def build_bill_categories(path: Path = DEFAULT_BILL_ANNOTATIONS) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    by_category: dict[str, dict[str, Any]] = {}
    for item in sorted(path.glob("*.yml")):
        annotation = read_yaml(item)
        if not isinstance(annotation, dict):
            continue
        category = bill_category(annotation)
        if not category or category in by_category:
            continue
        by_category[category] = {
            "category": category,
            "description": annotation.get("categoryDescription"),
            "order": category_order(annotation),
            "show": bool(annotation.get("showCategory", False)),
        }
    return sorted(
        by_category.values(),
        key=lambda item: (
            item.get("order") is None,
            item.get("order") or 0,
            item.get("category") or "",
        ),
    )


def build_process_annotations(path: Path = DEFAULT_PROCESS_NOTES) -> list[dict[str, Any]]:
    notes = read_yaml(path) if path.exists() else []
    if not isinstance(notes, list):
        notes = read_simple_process_notes(path) if path.exists() else []
    return [
        {"key": item.get("key"), "content": item.get("content")}
        for item in notes
        if isinstance(item, dict) and isinstance(item.get("key"), str)
    ]


def read_simple_process_notes(path: Path) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped == "---":
            index += 1
            continue
        if stripped.startswith("- "):
            if current:
                notes.append(current)
            current = {}
            stripped = stripped[2:]
            if ":" in stripped:
                key, value = stripped.split(":", 1)
                current[key.strip()] = value.strip()
            index += 1
            continue
        if current is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value == "|":
                index += 1
                block: list[str] = []
                while index < len(lines):
                    block_line = lines[index]
                    if block_line.startswith("  ") or not block_line.strip():
                        if block_line.startswith("    "):
                            block.append(block_line[4:])
                        elif block_line.startswith("  "):
                            block.append(block_line[2:])
                        else:
                            block.append("")
                        index += 1
                        continue
                    break
                current[key] = "\n".join(block).rstrip() + "\n"
                continue
            current[key] = value
        index += 1
    if current:
        notes.append(current)
    return notes


def build_static_pages(
    *,
    bill_annotations: Path = DEFAULT_BILL_ANNOTATIONS,
    contact: Path = DEFAULT_CONTACT,
    participation: Path = DEFAULT_PARTICIPATION,
    process_notes: Path = DEFAULT_PROCESS_NOTES,
) -> dict[str, Any]:
    return {
        "bill-categories.json": build_bill_categories(bill_annotations),
        "contact.json": page_text(contact),
        "participation.json": page_text(participation),
        "process-annotations.json": build_process_annotations(process_notes),
    }


def compare_static_pages(
    generated: dict[str, Any],
    legacy: Path | None = None,
) -> dict[str, Any]:
    matches = collections.Counter()
    mismatches = collections.Counter()
    examples: list[dict[str, Any]] = []
    for name, value in generated.items():
        legacy_path = legacy / name if legacy is not None else None
        old = read_json(legacy_path) if legacy_path is not None and legacy_path.exists() else None
        if value == old:
            matches[name] += 1
        else:
            mismatches[name] += 1
            examples.append(
                {
                    "file": name,
                    "generatedCount": len(value) if isinstance(value, list) else None,
                    "legacyCount": len(old) if isinstance(old, list) else None,
                }
            )
    return {
        "counts": {
            "generatedFiles": len(generated),
            "legacyFilesCompared": sum(1 for name in generated if legacy is not None and (legacy / name).exists()),
        },
        "fileMatches": {name: matches[name] for name in generated},
        "fileMismatches": {name: mismatches[name] for name in generated},
        "examples": examples,
    }


def build_generated_static_pages(
    *,
    bill_annotations: Path = DEFAULT_BILL_ANNOTATIONS,
    contact: Path = DEFAULT_CONTACT,
    participation: Path = DEFAULT_PARTICIPATION,
    process_notes: Path = DEFAULT_PROCESS_NOTES,
    legacy: Path | None = None,
    output: Path = DEFAULT_OUTPUT,
    report: Path = DEFAULT_REPORT,
) -> dict[str, Any]:
    generated = build_static_pages(
        bill_annotations=bill_annotations,
        contact=contact,
        participation=participation,
        process_notes=process_notes,
    )
    for name, value in generated.items():
        write_json(output / name, value)
    comparison = compare_static_pages(generated, legacy)
    comparison["comparisonEnabled"] = legacy is not None
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived static page data")
    parser.add_argument("--bill-annotations", type=Path, default=DEFAULT_BILL_ANNOTATIONS)
    parser.add_argument("--contact", type=Path, default=DEFAULT_CONTACT)
    parser.add_argument("--participation", type=Path, default=DEFAULT_PARTICIPATION)
    parser.add_argument("--process-notes", type=Path, default=DEFAULT_PROCESS_NOTES)
    parser.add_argument("--legacy", type=Path, help="Optional archived data for comparison only")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    arguments = parser.parse_args()
    summary = build_generated_static_pages(
        bill_annotations=arguments.bill_annotations,
        contact=arguments.contact,
        participation=arguments.participation,
        process_notes=arguments.process_notes,
        legacy=arguments.legacy,
        output=arguments.output,
        report=arguments.report,
    )
    exact = sum(1 for value in summary["fileMismatches"].values() if value == 0)
    print(
        "Generated static page data: "
        + (f"{exact}/{summary['counts']['generatedFiles']} files match legacy exactly" if arguments.legacy else f"{summary['counts']['generatedFiles']} files; legacy comparison disabled")
    )
    print(f"Static page parity report: {arguments.report}")


if __name__ == "__main__":
    main()
