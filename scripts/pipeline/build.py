"""Measure a strict static build, including preparation, for migration benchmarks."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    started = monotonic()
    report_path = ROOT / ".artifacts" / "build-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {"status": "running"}
    report_path.write_text(json.dumps(report) + "\n", encoding="utf-8")
    (report_path.parent / 'astro-parity-report.json').unlink(missing_ok=True)
    try:
        report["releaseId"] = json.loads((ROOT / ".artifacts/current.json").read_text())["releaseId"]
        subprocess.run(
            ["npm", "run", "build"], cwd=ROOT, check=True,
            env={**os.environ, "CAPITOL_TRACKER_STRICT_RELEASE": "1"},
        )
        report["renderSeconds"] = round(monotonic() - started, 3)
        subprocess.run([sys.executable, "scripts/pipeline/verify_pages.py"], cwd=ROOT, check=True)
        report["pageChecks"] = json.loads((ROOT / ".artifacts/page-check-report.json").read_text())
        files = [path for path in (ROOT / "build").rglob("*") if path.is_file()]
        report.update(status="succeeded", files=len(files), bytes=sum(path.stat().st_size for path in files))
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        report["seconds"] = round(monotonic() - started, 3)
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
