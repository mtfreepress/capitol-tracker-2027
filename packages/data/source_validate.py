"""Reject incomplete local source snapshots before replacing generated data."""
import argparse
import json
from pathlib import Path

from packages.interface.documents import DOCUMENT_TYPES, parse_bill_filter, safe_document_filename
from packages.interface.session import load_session_config
from packages.interface.votes import load_bill_list

ROOT = Path(__file__).resolve().parents[2]


def validate_sources(state: Path, documents: Path, session_id: int) -> list[str]:
    errors = []
    bills = load_bill_list(state, session_id)
    if not bills:
        return ["Acquired bill list is empty"]
    session = state / "sessions" / str(session_id)
    features_path = session / "source-features.json"
    require_hearings = features_path.exists() and json.loads(features_path.read_text()).get("hearings") is True
    if not (state / "legislators/lookup.json").is_file():
        errors.append("Missing acquired legislator lookup")
    for bill in bills:
        key = f"{bill['billType']}-{bill['billNumber']}"
        parse_bill_filter([key])
        if not (session / "bills/records" / f"{key}.json").is_file():
            errors.append(f"Missing source bill: {key}")
        for stream in ("votes", "executive-actions", *(["hearings"] if require_hearings else [])):
            path = session / stream / f"{key}.json"
            if not path.is_file() or not isinstance(json.loads(path.read_text()), list):
                errors.append(f"Missing or invalid {stream} snapshot: {key}")
        for kind in DOCUMENT_TYPES:
            metadata = session / "documents/metadata" / kind / f"{key}.json"
            if not metadata.is_file():
                errors.append(f"Missing {kind} metadata: {key}")
                continue
            selected = json.loads(metadata.read_text())
            if not isinstance(selected, list):
                errors.append(f"Invalid {kind} metadata (expected array): {key}")
                continue
            for document in selected:
                if not isinstance(document, dict) or "fileName" not in document or "id" not in document:
                    errors.append(f"Invalid {kind} document record: {key}")
                    continue
                filename = safe_document_filename(document["fileName"])
                pdf = documents / kind / key / filename
                if not pdf.is_file() or not pdf.stat().st_size:
                    errors.append(f"Missing acquired document: {kind}/{key}/{filename}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=ROOT / "packages/interface/state")
    parser.add_argument("--documents", type=Path, default=ROOT / ".documents")
    arguments = parser.parse_args()
    errors = validate_sources(arguments.state, arguments.documents, load_session_config().session_id)
    if errors:
        raise SystemExit("Incomplete local acquisition:\n" + "\n".join(errors[:25]) + f"\n{len(errors)} errors; acquire or restore the missing inputs")
    print("Source bills, votes, executive actions, and document archive are complete")


if __name__ == "__main__":
    main()
