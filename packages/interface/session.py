from __future__ import annotations

import json
from dataclasses import dataclass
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
    sine_die_date: date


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
    if data["schemaVersion"] != 1:
        raise ValueError(f"unsupported session config schema: {data['schemaVersion']}")

    numeric = required - {"schemaVersion", "sineDieDate"}
    invalid = sorted(key for key in numeric if not isinstance(data[key], int))
    if invalid:
        raise ValueError(f"session config values must be integers: {invalid}")

    if not isinstance(data["sineDieDate"], str):
        raise ValueError("session config sineDieDate must be a YYYY-MM-DD string")
    try:
        sine_die_date = date.fromisoformat(data["sineDieDate"])
    except ValueError as error:
        raise ValueError("session config sineDieDate must be a YYYY-MM-DD string") from error

    return SessionConfig(
        session_id=data["sessionId"],
        session_ordinal=data["sessionOrdinal"],
        legislature_ordinal=data["legislatureOrdinal"],
        session_year=data["sessionYear"],
        site_year=data["siteYear"],
        sine_die_date=sine_die_date,
    )
