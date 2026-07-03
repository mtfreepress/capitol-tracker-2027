from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from packages.contracts.release import (
    REQUIRED_BILL_KEYS,
    REQUIRED_LAWMAKER_KEYS,
    REQUIRED_RELEASE_KEYS,
    SCHEMA_VERSION,
)
from packages.data.release import DEFAULT_OUTPUT

DOCUMENT_INDEX_TYPES = ("bill-texts", "amendments", "fiscal-notes", "legal-notes", "veto-letters")


def validate_release(artifacts: Path) -> list[str]:
    errors: list[str] = []
    pointer = json.loads((artifacts / "current.json").read_text(encoding="utf-8"))
    release_root = artifacts / "releases" / pointer["releaseId"]
    manifest = json.loads((release_root / "manifest.json").read_text(encoding="utf-8"))

    missing_manifest_keys = REQUIRED_RELEASE_KEYS - manifest.keys()
    if missing_manifest_keys:
        errors.append(f"manifest missing keys: {sorted(missing_manifest_keys)}")
    if manifest.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"unsupported schema version: {manifest.get('schemaVersion')}")

    for relative, expected in manifest.get("files", {}).items():
        path = release_root / relative
        if not path.exists():
            errors.append(f"missing release file: {relative}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected["sha256"]:
            errors.append(f"checksum mismatch: {relative}")
        if path.stat().st_size != expected["bytes"]:
            errors.append(f"size mismatch: {relative}")

    bill_files = sorted((release_root / "data/bills").glob("*.json"))
    action_count = 0
    actions_with_votes = 0
    for path in bill_files:
        bill = json.loads(path.read_text(encoding="utf-8"))
        missing = REQUIRED_BILL_KEYS - bill.keys()
        if missing:
            errors.append(f"{path.name} missing bill keys: {sorted(missing)}")
        if not isinstance(bill.get("actions"), list):
            errors.append(f"{path.name} actions is not an array")
            continue
        action_count += len(bill["actions"])
        for index, action in enumerate(bill["actions"]):
            if not isinstance(action, dict):
                errors.append(f"{path.name} actions[{index}] is not an object")
                continue
            vote = action.get("vote")
            if vote:
                actions_with_votes += 1
                if not isinstance(vote, dict):
                    errors.append(f"{path.name} actions[{index}] vote is not an object")
                elif not isinstance(vote.get("votes"), list):
                    errors.append(f"{path.name} actions[{index}] vote.votes is not an array")

    lawmaker_files = sorted((release_root / "data/lawmakers").glob("*.json"))
    for path in lawmaker_files:
        lawmaker = json.loads(path.read_text(encoding="utf-8"))
        missing = REQUIRED_LAWMAKER_KEYS - lawmaker.keys()
        if missing:
            errors.append(f"{path.name} missing lawmaker keys: {sorted(missing)}")

    expected_counts = manifest.get("counts", {})
    if len(bill_files) != expected_counts.get("bills"):
        errors.append("bill file count does not match manifest")
    if len(lawmaker_files) != expected_counts.get("lawmakers"):
        errors.append("lawmaker file count does not match manifest")
    if expected_counts.get("actions") is not None and action_count != expected_counts.get("actions"):
        errors.append("action count does not match manifest")
    if (
        expected_counts.get("actionsWithVotes") is not None
        and actions_with_votes != expected_counts.get("actionsWithVotes")
    ):
        errors.append("actions-with-votes count does not match manifest")

    document_index = release_root / "data/documents/index.json"
    if document_index.exists():
        documents = json.loads(document_index.read_text(encoding="utf-8"))
        if not isinstance(documents, dict):
            errors.append("document index is not an object")
        else:
            missing_types = [
                document_type
                for document_type in DOCUMENT_INDEX_TYPES
                if document_type not in documents
            ]
            if missing_types:
                errors.append(f"document index missing keys: {missing_types}")
            for document_type in DOCUMENT_INDEX_TYPES:
                if document_type in documents and not isinstance(documents[document_type], dict):
                    errors.append(f"document index {document_type} is not an object")

    amendments = release_root / "data/documents/bills-with-amendments.txt"
    if amendments.exists() and not amendments.read_text(encoding="utf-8").strip():
        errors.append("bills-with-amendments.txt is empty")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a Capitol Tracker data release")
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    errors = validate_release(arguments.artifacts)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        raise SystemExit(1)
    print("Release validation passed")


if __name__ == "__main__":
    main()
