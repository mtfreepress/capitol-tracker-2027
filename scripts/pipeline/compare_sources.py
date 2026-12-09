"""Compare complete acquired source archives without cache/provenance noise."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from packages.interface.persistence import check_sources, digest_file, encode, session_identity
from packages.interface.session import DEFAULT_SESSION_CONFIG


def fingerprints(state: Path, documents: Path, identity: dict) -> dict[str, str]:
    check_sources(state, documents, identity)
    result = {}
    roots = (("state/sessions", state / "sessions"),
             ("state/legislators", state / "legislators"), ("documents", documents))
    for prefix, root in roots:
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Source comparison rejects symlinks: {path}")
            if not path.is_file() or path.name == ".DS_Store":
                continue
            key = f"{prefix}/{path.relative_to(root).as_posix()}"
            if path.suffix == ".json":
                result[key] = hashlib.sha256(encode(json.loads(path.read_bytes()))).hexdigest()
            else:
                result[key] = digest_file(path)
    return result


def compare(left: dict[str, str], right: dict[str, str]) -> dict:
    changed = sorted(key for key in left.keys() & right.keys() if left[key] != right[key])
    added, removed = sorted(right.keys() - left.keys()), sorted(left.keys() - right.keys())
    return {"equal": not (changed or added or removed), "leftFiles": len(left), "rightFiles": len(right),
            "changed": changed, "added": added, "removed": removed}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for side in ("left", "right"):
        parser.add_argument(f"--{side}-state", type=Path, required=True)
        parser.add_argument(f"--{side}-documents", type=Path, required=True)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--report", type=Path, default=Path(".artifacts/source-comparison.json"))
    args = parser.parse_args()
    report = {"status": "running"}
    try:
        identity = session_identity(args.session_config)
        report.update(compare(fingerprints(args.left_state, args.left_documents, identity),
                              fingerprints(args.right_state, args.right_documents, identity)), status="succeeded")
        print(json.dumps({"status": report["status"], "equal": report["equal"],
                          "leftFiles": report["leftFiles"], "rightFiles": report["rightFiles"],
                          "changedFiles": len(report["changed"]), "addedFiles": len(report["added"]),
                          "removedFiles": len(report["removed"]), "report": str(args.report)}, indent=2))
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_bytes(encode(report))
    if not report["equal"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
