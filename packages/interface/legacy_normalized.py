from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_URL = (
    "https://raw.githubusercontent.com/mtfreepress/"
    "legislative-interface-2027/refs/heads/main"
)
DEFAULT_SOURCE = ROOT / "src" / "data"
DEFAULT_PUBLIC = ROOT / "public"
DATA_FILES = (
    "bills.json",
    "lawmakers.json",
    "header.json",
    "articles.json",
    "calendar.json",
    "house.json",
    "senate.json",
    "governor.json",
    "bill-categories.json",
    "process-annotations.json",
    "contact.json",
)


def request_headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return {}
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
    }


def join_url(base_url: str, relative: str) -> str:
    return f"{base_url.rstrip('/')}/{relative.lstrip('/')}"


def fetch_bytes(url: str, *, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers=request_headers())
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def atomic_write(path: Path, contents: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == contents:
        return False

    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def fetch_json_file(base_url: str, relative: str, destination: Path) -> bool:
    contents = fetch_bytes(join_url(base_url, relative))
    json.loads(contents.decode("utf-8"))
    return atomic_write(destination, contents)


def fetch_text_file(base_url: str, relative: str, destination: Path) -> bool:
    contents = fetch_bytes(join_url(base_url, relative))
    contents.decode("utf-8")
    return atomic_write(destination, contents)


def bill_identifier(bill: dict[str, Any]) -> str:
    return f"{bill['billType']}-{bill['billNumber']}"


def fetch_bill_actions(
    *,
    base_url: str,
    source: Path,
    concurrency: int,
) -> dict[str, int]:
    list_contents = fetch_bytes(join_url(base_url, "interface/list-bills-2.json"))
    bills = json.loads(list_contents.decode("utf-8"))
    if not isinstance(bills, list):
        raise ValueError("interface/list-bills-2.json must contain an array")

    output = source / "bills"
    output.mkdir(parents=True, exist_ok=True)
    identifiers = [bill_identifier(bill) for bill in bills]

    def fetch_one(identifier: str) -> bool:
        filename = f"{identifier}-actions.json"
        contents = fetch_bytes(join_url(base_url, f"output/data/bills/{filename}"))
        actions = json.loads(contents.decode("utf-8"))
        if not isinstance(actions, list):
            raise ValueError(f"{filename} must contain an array")
        return atomic_write(output / filename, contents)

    changed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        for did_change in executor.map(fetch_one, identifiers):
            changed += int(did_change)

    return {"total": len(identifiers), "changed": changed}


def refresh_legacy_normalized_data(
    *,
    base_url: str = DEFAULT_BASE_URL,
    source: Path = DEFAULT_SOURCE,
    public: Path = DEFAULT_PUBLIC,
    concurrency: int = 16,
    verbose: bool = True,
) -> dict[str, Any]:
    def log(message: str) -> None:
        if verbose:
            print(message, flush=True)

    changed_files = 0
    for name in DATA_FILES:
        log(f"Fetching {name}...")
        changed_files += int(fetch_json_file(base_url, f"output/data/{name}", source / name))

    log("Fetching bill actions...")
    actions = fetch_bill_actions(base_url=base_url, source=source, concurrency=concurrency)

    log("Fetching document-index.json...")
    changed_files += int(
        fetch_json_file(base_url, "output/document-index.json", public / "document-index.json")
    )

    log("Fetching bills-with-amendments.txt...")
    changed_files += int(
        fetch_text_file(
            base_url,
            "output/bills-with-amendments.txt",
            public / "bills-with-amendments.txt",
        )
    )

    return {
        "dataFiles": len(DATA_FILES),
        "changedFiles": changed_files + actions["changed"],
        "actionFiles": actions["total"],
        "changedActionFiles": actions["changed"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Refresh legacy normalized UI data from legislative-interface output"
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--public", type=Path, default=DEFAULT_PUBLIC)
    parser.add_argument("--concurrency", type=int, default=16)
    arguments = parser.parse_args()
    if arguments.concurrency < 1 or arguments.concurrency > 64:
        parser.error("--concurrency must be between 1 and 64")

    summary = refresh_legacy_normalized_data(
        base_url=arguments.base_url,
        source=arguments.source,
        public=arguments.public,
        concurrency=arguments.concurrency,
        verbose=True,
    )
    print(
        "Legacy normalized refresh complete: "
        f"{summary['changedFiles']} changed files, "
        f"{summary['actionFiles']} action files checked"
    )


if __name__ == "__main__":
    main()
