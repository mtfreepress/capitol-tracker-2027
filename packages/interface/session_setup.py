"""Refresh or rebuild session-owned roster inputs before canonical imports."""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import date
from pathlib import Path

from packages.interface.acquire import atomic_write_json
from packages.interface.session import load_session_config
from packages.interface.session_inputs import ROOT, SOURCE_NAMES, export_inputs, fetch_sources
from packages.interface.references import acquire as acquire_references, build_lookup


def setup(*, offline=False):
    config = load_session_config()
    source_root = ROOT / "packages/interface/state"
    saved = source_root / "sessions" / str(config.session_id) / "session-inputs"
    if offline:
        sources = {name: json.loads((saved / f"{name}.json").read_text()) for name in SOURCE_NAMES}
        provenance = {name: "restored session source" for name in sources}
    else:
        sources, provenance = fetch_sources(config.session_id, "https://api.legmt.gov", source_root / "http")
    output = config.input_files["lawmakerRoster"].parent
    overrides_path = ROOT / "inputs/session-overrides" / f"session-{config.session_id}.json"
    overrides = json.loads(overrides_path.read_text()) if overrides_path.exists() else {}
    contacts_path = overrides_path.with_name(f"session-{config.session_id}-contacts.csv")
    report = export_inputs(sources, config.session_id, output, overrides, provenance, contacts_path=contacts_path)
    metadata = report["session"]
    expected = {"sessionOrdinal": config.session_ordinal, "sessionYear": config.session_year,
                "legislatureOrdinal": config.legislature_ordinal}
    if config.legislature_id is not None:
        expected["legislatureId"] = config.legislature_id
    if any(metadata[key] != value for key, value in expected.items()):
        raise ValueError("Source session identity differs from configured identity")
    actual_end = (metadata.get("sineDieDate") or "")[:10] or None
    configured_end = config.sine_die_date.isoformat() if config.sine_die_date else None
    if actual_end != configured_end:
        if configured_end is None and actual_end is not None:
            if date.fromisoformat(actual_end) < date.fromisoformat(metadata["startDate"][:10]):
                raise ValueError("Official session end date precedes its start date")
            configuration_path = ROOT / "config/session.json"
            effective = json.loads(configuration_path.read_text())
            effective["sineDieDate"] = actual_end
            atomic_write_json(configuration_path, effective)
        else:
            raise ValueError(f"Session end date changed upstream: {actual_end!r}; review the explicit date override")
    for name, value in sources.items():
        atomic_write_json(saved / f"{name}.json", value)
    target = source_root / "legislators"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("list.json", "lookup.json"):
        shutil.copyfile(output / "state/legislators" / name, target / name)
    roster = json.loads((output / "legislator-roster.json").read_text())
    if offline:
        reference_sources = saved.parent / "reference-sources.json"
        if reference_sources.exists():
            atomic_write_json(saved.parent / "references.json", build_lookup({**sources, **json.loads(reference_sources.read_text())}, roster, config.session_id))
    else:
        acquire_references(source_root, config, sources, roster)
    print(f"Prepared session inputs: {report['legislators']} lawmakers, {report['standingCommittees']} committees")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    setup(offline=parser.parse_args().offline)


if __name__ == "__main__":
    main()
