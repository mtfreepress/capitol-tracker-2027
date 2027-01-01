from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SESSION_CONFIG = ROOT / "config" / "session.json"


@dataclass(frozen=True)
class SessionConfig:
    session_id: int
    session_ordinal: int
    legislature_ordinal: int
    session_year: int
    site_year: int
    sine_die_date: date | None
    input_files: dict[str, Path] = field(default_factory=dict)
    legislature_id: int | None = None


def load_session_config(path: Path = DEFAULT_SESSION_CONFIG) -> SessionConfig:
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "schemaVersion",
        "sessionId",
        "sessionOrdinal",
        "legislatureOrdinal",
        "sessionYear",
        "siteYear",
        "sineDieDate",
    }
    missing = required - data.keys()
    if missing:
        raise ValueError(f"session config missing keys: {sorted(missing)}")
    if type(data["schemaVersion"]) is not int or data["schemaVersion"] != 1:
        raise ValueError(f"unsupported session config schema: {data['schemaVersion']}")

    numeric = required - {"schemaVersion", "sineDieDate"}
    invalid = sorted(key for key in numeric if type(data[key]) is not int or data[key] < 1)
    if invalid:
        raise ValueError(f"session config values must be positive integers: {invalid}")

    sine_die_date = None
    if data["sineDieDate"] is not None:
        if not isinstance(data["sineDieDate"], str):
            raise ValueError("session config sineDieDate must be null or a YYYY-MM-DD string")
        try:
            sine_die_date = date.fromisoformat(data["sineDieDate"])
        except ValueError as error:
            raise ValueError("session config sineDieDate must be null or a YYYY-MM-DD string") from error
        if sine_die_date.isoformat() != data["sineDieDate"]:
            raise ValueError("session config sineDieDate must be null or a YYYY-MM-DD string")
    if "legislatureId" in data and (type(data["legislatureId"]) is not int or data["legislatureId"] < 1):
        raise ValueError("legislatureId must be a positive integer")

    input_files = data.get("inputFiles", {})
    if not isinstance(input_files, dict):
        raise ValueError("session config inputFiles must be an object")
    resolved_inputs = {}
    input_root = path.resolve().parent.parent / "inputs"
    for name, value in input_files.items():
        if not isinstance(value, str) or Path(value).is_absolute() or ".." in Path(value).parts:
            raise ValueError(f"Invalid configured input path: {name}")
        resolved = (path.resolve().parent.parent / value).resolve()
        if not resolved.is_relative_to(input_root.resolve()):
            raise ValueError(f"Configured input must be under inputs/: {name}")
        resolved_inputs[name] = resolved

    return SessionConfig(
        session_id=data["sessionId"],
        session_ordinal=data["sessionOrdinal"],
        legislature_ordinal=data["legislatureOrdinal"],
        session_year=data["sessionYear"],
        site_year=data["siteYear"],
        sine_die_date=sine_die_date,
        input_files=resolved_inputs,
        legislature_id=data.get("legislatureId"),
    )


def configured_input(name: str, path: Path = DEFAULT_SESSION_CONFIG, *, default: Path | None = None) -> Path:
    config = load_session_config(path)
    if name not in config.input_files:
        if default is not None:
            return default
        raise ValueError(f"session config inputFiles missing {name}")
    result = config.input_files[name]
    # Session setup creates these files after the generator modules are imported.
    # Resolve the paths now and let readers require the files when used.
    if result.is_relative_to(path.resolve().parent.parent / "inputs/generated"):
        return result
    directory_input = name in {"billAnnotations", "lawmakerAnnotations", "pageAnnotations"}
    if not (result.is_dir() if directory_input else result.is_file()):
        raise FileNotFoundError(f"Configured input is missing: {name}: {result}")
    return result
