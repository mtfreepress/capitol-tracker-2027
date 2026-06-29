from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from packages.contracts.release import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "src" / "data"
DEFAULT_PUBLIC = ROOT / "public"
DEFAULT_OUTPUT = ROOT / ".artifacts"
DEFAULT_GENERATED_ACTIONS = DEFAULT_OUTPUT / "generated" / "actions"
DEFAULT_GENERATED_BILLS = DEFAULT_OUTPUT / "generated" / "bills" / "bills.json"
SOURCE_DERIVED_BILL_FIELDS = (
    "key",
    "identifier",
    "identifierLong",
    "chamber",
    "title",
    "session",
    "lcIdentifier",
    "type",
    "sponsor",
    "subjects",
    "voteRequirements",
    "voteMajorityRequired",
    "lawsUrl",
)


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8") + b"\n"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_digest(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def previous_release(output: Path) -> tuple[dict[str, Any], Path] | None:
    pointer_path = output / "current.json"
    if not pointer_path.exists():
        return None
    pointer = read_json(pointer_path)
    root = output / "releases" / pointer["releaseId"]
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return None
    return read_json(manifest_path), root


def bill_search_record(bill: dict[str, Any]) -> dict[str, Any]:
    return {
        key: bill.get(key)
        for key in (
            "key",
            "identifier",
            "title",
            "type",
            "chamber",
            "status",
            "sponsor",
            "progress",
            "isMajorBill",
            "majorBillCategory",
            "isOnCalendar",
        )
        if key in bill
    }


def lawmaker_search_record(lawmaker: dict[str, Any]) -> dict[str, Any]:
    return {
        key: lawmaker.get(key)
        for key in (
            "key",
            "title",
            "name",
            "lastName",
            "party",
            "chamber",
            "district",
            "locale",
            "phone",
            "email",
            "isActive",
            "imageSlug",
        )
        if key in lawmaker
    }


def action_file(source: Path, identifier: str) -> Path:
    return source / "bills" / f"{identifier.replace(' ', '-')}-actions.json"


def generated_action_file(generated_actions: Path, identifier: str) -> Path:
    return generated_actions / f"{identifier.replace(' ', '-')}-actions.json"


def load_generated_bill_overlays(path: Path | None) -> dict[str, dict[str, Any]]:
    if not path or not path.exists():
        return {}
    generated = read_json(path)
    if not isinstance(generated, list):
        raise ValueError(f"generated bills preview must be an array: {path}")
    overlays: dict[str, dict[str, Any]] = {}
    for bill in generated:
        if not isinstance(bill, dict) or not isinstance(bill.get("identifier"), str):
            continue
        overlays[bill["identifier"]] = {
            field: bill[field]
            for field in SOURCE_DERIVED_BILL_FIELDS
            if field in bill
        }
    return overlays


def apply_generated_bill_overlays(
    bills: list[dict[str, Any]],
    overlays: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if not overlays:
        return bills
    return [
        {**bill, **overlays.get(bill.get("identifier"), {})}
        for bill in bills
    ]


def build_release(
    source: Path,
    public: Path,
    output: Path,
    generated_actions: Path | None = None,
    generated_bills: Path | None = None,
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    generated_actions = generated_actions or output / "generated" / "actions"
    generated_bills = generated_bills or output / "generated" / "bills" / "bills.json"
    bill_overlays = load_generated_bill_overlays(generated_bills)
    bills = apply_generated_bill_overlays(read_json(source / "bills.json"), bill_overlays)
    lawmakers = read_json(source / "lawmakers.json")
    committees = read_json(source / "committees.json")
    calendar = read_json(source / "calendar.json")

    temporary_root = Path(tempfile.mkdtemp(prefix="capitol-release-", dir=output))
    release_root = temporary_root / "release"
    try:
        write_json(release_root / "data/indexes/bills.json", [bill_search_record(b) for b in bills])
        write_json(
            release_root / "data/indexes/lawmakers.json",
            [lawmaker_search_record(l) for l in lawmakers],
        )
        write_json(
            release_root / "data/indexes/committees.json",
            [{"key": c["key"], "name": c["name"], "chamber": c.get("chamber")} for c in committees],
        )
        write_json(release_root / "data/collections/bills.json", bills)
        write_json(release_root / "data/collections/lawmakers.json", lawmakers)
        write_json(release_root / "data/collections/committees.json", committees)

        action_count = 0
        actions_with_votes = 0
        generated_action_files = 0
        generated_bill_overlays = 0
        for bill in bills:
            detail = dict(bill)
            if bill.get("identifier") in bill_overlays:
                generated_bill_overlays += 1
            generated_actions_path = generated_action_file(generated_actions, bill["identifier"])
            if generated_actions_path.exists():
                generated_action_files += 1
            actions_path = (
                generated_actions_path
                if generated_actions_path.exists()
                else action_file(source, bill["identifier"])
            )
            detail["actions"] = read_json(actions_path) if actions_path.exists() else []
            action_count += len(detail["actions"])
            actions_with_votes += sum(1 for action in detail["actions"] if action.get("vote"))
            write_json(release_root / f"data/bills/{bill['key']}.json", detail)

        for lawmaker in lawmakers:
            write_json(release_root / f"data/lawmakers/{lawmaker['key']}.json", lawmaker)

        for committee in committees:
            write_json(release_root / f"data/committees/{committee['key']}.json", committee)

        calendar_meta = {
            key: value
            for key, value in calendar.items()
            if key not in {
                "dateMap",
                "scheduledHearings",
                "scheduledFloorDebates",
                "scheduledFinalVotes",
            }
        }
        calendar_meta["dates"] = [
            {
                "key": day["key"],
                "date": day["date"],
                "hearings": [1] if day.get("hearings") else [],
                "floorDebates": [1] if day.get("floorDebates") else [],
                "finalVotes": [1] if day.get("finalVotes") else [],
            }
            for day in calendar.get("dates", [])
        ]
        write_json(release_root / "data/calendar/index.json", calendar_meta)
        for date_key, day in calendar.get("dateMap", {}).items():
            write_json(release_root / f"data/calendar/days/{date_key}.json", day)

        passthrough = (
            "articles.json",
            "bill-categories.json",
            "contact.json",
            "governor.json",
            "house.json",
            "participation.json",
            "process-annotations.json",
            "senate.json",
        )
        for name in passthrough:
            path = source / name
            if path.exists():
                write_json(release_root / f"data/pages/{name}", read_json(path))

        document_index = public / "document-index.json"
        if document_index.exists():
            write_json(release_root / "data/documents/index.json", read_json(document_index))

        amendments = public / "bills-with-amendments.txt"
        if amendments.exists():
            target = release_root / "data/documents/bills-with-amendments.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(amendments.read_text(encoding="utf-8"), encoding="utf-8")

        source_fingerprint = tree_fingerprint(release_root)
        prior = previous_release(output)
        prior_manifest, prior_root = prior if prior else ({}, Path())
        prior_header = prior_root / "data/pages/header.json" if prior else None
        if (
            prior_header
            and prior_header.exists()
            and prior_manifest.get("sourceFingerprint") == source_fingerprint
        ):
            header = read_json(prior_header)
        else:
            header = read_json(source / "header.json")
        write_json(release_root / "data/pages/header.json", header)

        files = {}
        release_hash = hashlib.sha256()
        for path in sorted(p for p in release_root.rglob("*") if p.is_file()):
            relative = path.relative_to(release_root).as_posix()
            digest = file_digest(path)
            files[relative] = {"sha256": digest, "bytes": path.stat().st_size}
            release_hash.update(relative.encode("utf-8"))
            release_hash.update(b"\0")
            release_hash.update(digest.encode("ascii"))
            release_hash.update(b"\n")

        release_id = release_hash.hexdigest()[:16]
        generated_at = datetime.now(timezone.utc).isoformat()
        manifest = {
            "schemaVersion": SCHEMA_VERSION,
            "releaseId": release_id,
            "generatedAt": generated_at,
            "sourceFingerprint": source_fingerprint,
            "counts": {
                "bills": len(bills),
                "lawmakers": len(lawmakers),
                "committees": len(committees),
                "calendarDays": len(calendar.get("dateMap", {})),
                "actions": action_count,
                "actionsWithVotes": actions_with_votes,
                "generatedActionFiles": generated_action_files,
                "generatedBillOverlays": generated_bill_overlays,
            },
            "files": files,
        }
        write_json(release_root / "manifest.json", manifest)

        releases = output / "releases"
        releases.mkdir(parents=True, exist_ok=True)
        final_release = releases / release_id
        if final_release.exists():
            shutil.rmtree(temporary_root)
        else:
            os.replace(release_root, final_release)
            shutil.rmtree(temporary_root)

        prior_pointer = read_json(output / "current.json") if (output / "current.json").exists() else {}
        pointer = (
            prior_pointer
            if prior_pointer.get("releaseId") == release_id
            else {
                "schemaVersion": SCHEMA_VERSION,
                "releaseId": release_id,
                "generatedAt": generated_at,
                "manifest": f"releases/{release_id}/manifest.json",
            }
        )
        write_json(output / "current.json", pointer)
        return manifest
    except Exception:
        shutil.rmtree(temporary_root, ignore_errors=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an immutable Capitol Tracker data release")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--public", type=Path, default=DEFAULT_PUBLIC)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--generated-actions", type=Path, default=DEFAULT_GENERATED_ACTIONS)
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    manifest = build_release(
        arguments.source,
        arguments.public,
        arguments.output,
        arguments.generated_actions,
    )
    total_bytes = sum(item["bytes"] for item in manifest["files"].values())
    print(
        f"Built release {manifest['releaseId']}: "
        f"{len(manifest['files'])} files, {total_bytes / 1024 / 1024:.1f} MiB"
    )


if __name__ == "__main__":
    main()
