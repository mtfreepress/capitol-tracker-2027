"""Build locally with src/data, legacy adapters, and existing releases absent."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for name, value in attrs if name == "href" and value)


def check_routes(workspace: Path, release_id: str) -> int:
    release = workspace / ".artifacts/releases" / release_id
    routes = ["", "all-bills", "house", "senate", "governor", "calendar", "participation"]
    for entity in ("bills", "lawmakers", "committees"):
        records = json.loads((release / f"data/collections/{entity}.json").read_text())
        routes.extend(f"{entity}/{record['key']}" for record in records)
    calendar = json.loads((release / "data/calendar/index.json").read_text())
    routes.extend(f"calendar/{key}" for key in calendar["dateKeys"])
    missing = [route for route in routes if not (workspace / "build" / route / "index.html").is_file()]
    if missing:
        raise ValueError(f"Missing rendered routes: {missing[:10]}")
    session = json.loads((workspace / "config/session.json").read_text())
    base_path = os.environ.get("CAPITOL_BASE_PATH", os.environ.get("BASE_PATH", session["siteBasePath"]))
    page = PageLinks()
    page.feed((workspace / "build/index.html").read_text())
    if f"{base_path}/governor" not in {link.rstrip("/") for link in page.links}:
        raise ValueError("Homepage navigation does not use the configured base path")
    return len(routes)


def main() -> None:
    report_path = ROOT / ".artifacts" / "boundary-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    started = monotonic()
    report = {"status": "running", "networkAcquisition": False}
    report_path.write_text(json.dumps(report) + "\n", encoding="utf-8")

    def ignore(directory: str, names: list[str]) -> set[str]:
        excluded = {".git", "node_modules", ".artifacts", ".documents", ".pipeline-cache", ".deploy-stage", "build", "out", ".next", ".venv", "venv", "__pycache__", ".DS_Store"}
        relative = Path(directory).relative_to(ROOT).as_posix()
        if relative == "src":
            excluded.add("data")
        if relative in {"packages/data", "packages/interface"}:
            excluded.update({"legacy", "state"})
        if relative == "public":
            excluded.update({"bill-actions", "bill-texts", "amendments", "fiscal-notes", "legal-notes", "veto-letters", "document-index.json", "bills-with-amendments.txt"})
        return set(names) & excluded

    try:
        with tempfile.TemporaryDirectory(prefix="capitol-boundary-") as directory:
            workspace = Path(directory) / "repo"
            shutil.copytree(ROOT, workspace, ignore=ignore, symlinks=True)
            # Source snapshots are local test inputs. Hardlinks avoid copying gigabytes
            # of unchanged PDFs; the offline pipeline does not modify their contents.
            for relative in ("packages/interface/state", ".documents"):
                shutil.copytree(ROOT / relative, workspace / relative, copy_function=os.link, symlinks=True)
            (workspace / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
            absent = ["src/data", "packages/data/legacy", "packages/interface/legacy", ".artifacts"]
            if any((workspace / relative).exists() for relative in absent):
                raise RuntimeError("Isolated workspace contains excluded migration inputs")
            for name, command in (
                ("pipeline", [sys.executable, "scripts/pipeline/update.py", "--skip-acquire"]),
                ("build", [sys.executable, "scripts/pipeline/build.py"]),
            ):
                log = ROOT / ".artifacts" / f"boundary-{name}.log"
                print(f"Isolated {name}: {log}", flush=True)
                with log.open("w", encoding="utf-8") as output:
                    subprocess.run(command, cwd=workspace, check=True, stdout=output, stderr=subprocess.STDOUT)
            pointer = json.loads((workspace / ".artifacts/current.json").read_text())
            reference = json.loads((ROOT / ".artifacts/current.json").read_text())
            if pointer["releaseId"] != reference["releaseId"]:
                raise ValueError("Isolated release differs from the local canonical release; regenerate it first")
            report.update(
                status="succeeded", releaseId=pointer["releaseId"],
                excludedInputs=absent,
                checkedRoutes=check_routes(workspace, pointer["releaseId"]),
                build=json.loads((workspace / ".artifacts/build-report.json").read_text()),
            )
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        report["seconds"] = round(monotonic() - started, 3)
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Canonical boundary verified without legacy inputs or a pre-existing release")


if __name__ == "__main__":
    main()
