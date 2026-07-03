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
DEFAULT_GENERATED_ARTICLES = DEFAULT_OUTPUT / "generated" / "pages" / "articles.json"
DEFAULT_GENERATED_GOVERNOR = DEFAULT_OUTPUT / "generated" / "pages" / "governor.json"
DEFAULT_GENERATED_PAGES = DEFAULT_OUTPUT / "generated" / "pages"
DEFAULT_GENERATED_COMMITTEES = DEFAULT_OUTPUT / "generated" / "committees" / "committees.json"
DEFAULT_GENERATED_LAWMAKERS = DEFAULT_OUTPUT / "generated" / "lawmakers" / "lawmakers.json"
DEFAULT_GENERATED_CALENDAR = DEFAULT_OUTPUT / "generated" / "calendar" / "calendar.json"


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


def generated_action_file(generated_actions: Path, identifier: str) -> Path:
    return generated_actions / f"{identifier.replace(' ', '-')}-actions.json"


def require_path(path: Path, label: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required generated release input missing for {label}: {path}")
    return path


def load_generated_bills(path: Path | None) -> list[dict[str, Any]]:
    if not path:
        raise FileNotFoundError("Required generated bills path was not provided")
    require_path(path, "bills")
    generated = read_json(path)
    if not isinstance(generated, list):
        raise ValueError(f"generated bills must be an array: {path}")
    bills: list[dict[str, Any]] = []
    for bill in generated:
        if not isinstance(bill, dict) or not isinstance(bill.get("identifier"), str):
            raise ValueError(f"generated bill record is missing an identifier: {path}")
        bills.append(bill)
    return bills


def navigation_summary(lawmakers: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    def chamber_summary(chamber: str) -> dict[str, int]:
        active = [
            lawmaker for lawmaker in lawmakers
            if lawmaker.get("isActive") and lawmaker.get("chamber") == chamber
        ]
        return {
            "republicans": sum(1 for lawmaker in active if lawmaker.get("party") == "R"),
            "democrats": sum(1 for lawmaker in active if lawmaker.get("party") == "D"),
        }

    return {
        "house": chamber_summary("house"),
        "senate": chamber_summary("senate"),
    }


def build_release(
    source: Path,
    public: Path,
    output: Path,
    generated_actions: Path | None = None,
    generated_bills: Path | None = None,
    generated_articles: Path | None = None,
    generated_governor: Path | None = None,
    generated_pages: Path | None = None,
    generated_committees: Path | None = None,
    generated_lawmakers: Path | None = None,
    generated_calendar: Path | None = None,
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    generated_actions = generated_actions or output / "generated" / "actions"
    generated_bills = generated_bills or output / "generated" / "bills" / "bills.json"
    generated_articles = generated_articles or output / "generated" / "pages" / "articles.json"
    generated_governor = generated_governor or output / "generated" / "pages" / "governor.json"
    generated_pages = generated_pages or output / "generated" / "pages"
    generated_committees = generated_committees or output / "generated" / "committees" / "committees.json"
    generated_lawmakers = generated_lawmakers or output / "generated" / "lawmakers" / "lawmakers.json"
    generated_calendar = generated_calendar or output / "generated" / "calendar" / "calendar.json"
    bills = load_generated_bills(generated_bills)
    lawmakers = read_json(require_path(generated_lawmakers, "lawmakers"))
    committees = read_json(require_path(generated_committees, "committees"))
    calendar = read_json(require_path(generated_calendar, "calendar"))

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
        generated_bill_records = 0
        for bill in bills:
            detail = dict(bill)
            generated_bill_records += 1
            generated_actions_path = generated_action_file(generated_actions, bill["identifier"])
            require_path(generated_actions_path, f"actions for {bill['identifier']}")
            generated_action_files += 1
            detail["actions"] = read_json(generated_actions_path)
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
            "bill-categories.json",
            "contact.json",
            "participation.json",
            "process-annotations.json",
        )
        for name in passthrough:
            generated_page = generated_pages / name
            write_json(
                release_root / f"data/pages/{name}",
                read_json(require_path(generated_page, name)),
            )

        write_json(release_root / "data/pages/navigation.json", navigation_summary(lawmakers))

        write_json(
            release_root / "data/pages/articles.json",
            read_json(require_path(generated_articles, "articles page")),
        )

        write_json(
            release_root / "data/pages/governor.json",
            read_json(require_path(generated_governor, "governor page")),
        )

        for chamber in ("house", "senate"):
            generated_page = generated_pages / f"{chamber}.json"
            write_json(
                release_root / f"data/pages/{chamber}.json",
                read_json(require_path(generated_page, f"{chamber} page")),
            )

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
                "generatedBillRecords": generated_bill_records,
                "generatedBillOverlays": generated_bill_records,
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
    parser.add_argument("--generated-bills", type=Path, default=DEFAULT_GENERATED_BILLS)
    parser.add_argument("--generated-articles", type=Path, default=DEFAULT_GENERATED_ARTICLES)
    parser.add_argument("--generated-governor", type=Path, default=DEFAULT_GENERATED_GOVERNOR)
    parser.add_argument("--generated-pages", type=Path, default=DEFAULT_GENERATED_PAGES)
    parser.add_argument("--generated-committees", type=Path, default=DEFAULT_GENERATED_COMMITTEES)
    parser.add_argument("--generated-lawmakers", type=Path, default=DEFAULT_GENERATED_LAWMAKERS)
    parser.add_argument("--generated-calendar", type=Path, default=DEFAULT_GENERATED_CALENDAR)
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    manifest = build_release(
        arguments.source,
        arguments.public,
        arguments.output,
        arguments.generated_actions,
        arguments.generated_bills,
        arguments.generated_articles,
        arguments.generated_governor,
        arguments.generated_pages,
        arguments.generated_committees,
        arguments.generated_lawmakers,
        arguments.generated_calendar,
    )
    total_bytes = sum(item["bytes"] for item in manifest["files"].values())
    print(
        f"Built release {manifest['releaseId']}: "
        f"{len(manifest['files'])} files, {total_bytes / 1024 / 1024:.1f} MiB"
    )


if __name__ == "__main__":
    main()
