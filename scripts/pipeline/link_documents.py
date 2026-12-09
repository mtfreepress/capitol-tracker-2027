from __future__ import annotations

import argparse
import hashlib
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT_ROOT = ROOT / ".documents"
PUBLIC_ROOT = ROOT / "public"
DOCUMENT_TYPES = (
    "bill-texts",
    "amendments",
    "fiscal-notes",
    "legal-notes",
    "veto-letters",
)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def merge_directory(source: Path, destination: Path) -> None:
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        relative = path.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if digest(path) != digest(target):
                raise RuntimeError(f"document conflict: {path} and {target}")
            path.unlink()
        else:
            shutil.move(path, target)
    shutil.rmtree(source)


def link_documents() -> None:
    DOCUMENT_ROOT.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name in DOCUMENT_TYPES:
        storage = DOCUMENT_ROOT / name
        public = PUBLIC_ROOT / name
        storage.mkdir(parents=True, exist_ok=True)
        counts[name] = sum(1 for _ in storage.rglob("*.pdf"))

        if public.is_symlink():
            if public.resolve() != storage.resolve():
                raise RuntimeError(f"unexpected document symlink target: {public}")
            continue
        if public.exists():
            merge_directory(public, storage)
            counts[name] = sum(1 for _ in storage.rglob("*.pdf"))
        public.symlink_to(Path("..") / ".documents" / name, target_is_directory=True)
    print(f"Local document links point to {DOCUMENT_ROOT}")
    print(
        "Local document PDFs: "
        + ", ".join(f"{name}={counts[name]}" for name in DOCUMENT_TYPES)
    )
    if counts["bill-texts"] == 0:
        print(
            "No local bill text PDFs found; run "
            "python3 -m packages.interface.documents --types bill-texts "
            "after acquiring the bill list."
        )


def unlink_documents() -> None:
    for name in DOCUMENT_TYPES:
        public = PUBLIC_ROOT / name
        if public.is_symlink():
            public.unlink()
        elif public.exists() and any(public.rglob("*.pdf")):
            raise RuntimeError(
                f"{public} contains PDFs; run "
                "python3 scripts/pipeline/link_documents.py before building"
            )
    for name in ("document-index.json", "bills-with-amendments.txt"):
        (PUBLIC_ROOT / name).unlink(missing_ok=True)
    print("Production build excludes the local document archive")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage local PDF links under public/")
    parser.add_argument("--unlink", action="store_true")
    arguments = parser.parse_args()
    if arguments.unlink:
        unlink_documents()
    else:
        link_documents()


if __name__ == "__main__":
    main()
