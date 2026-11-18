"""Owned normalization inputs, independent of the retired transformer."""
import json
from pathlib import Path

from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2] / "inputs" / "normalization"


def read_rule(name: str):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


ACTIONS = read_rule("actions.json")
BILL_STATUSES = read_rule("bill-statuses.json")
LAWMAKER_NAME_CLEANING = read_rule("lawmaker-names.json")
MANUAL_SIGNINGS = json.loads(configured_input("manualSignings").read_text(encoding="utf-8"))
MANUAL_VETOS = json.loads(configured_input("manualVetos").read_text(encoding="utf-8"))
LAWMAKER_REPLACEMENTS = json.loads(configured_input("lawmakerReplacements").read_text(encoding="utf-8"))
