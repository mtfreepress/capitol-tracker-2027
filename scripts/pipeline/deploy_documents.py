from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import monotonic

try:
    from scripts.pipeline.deploy import (
        build_manifest,
        delete_removed,
        diff_manifests,
        file_metadata,
        invalidate,
        read_remote_manifest,
        upload_changed,
        upload_manifest,
    )
except ModuleNotFoundError:
    from deploy import (
        build_manifest,
        delete_removed,
        diff_manifests,
        file_metadata,
        invalidate,
        read_remote_manifest,
        upload_changed,
        upload_manifest,
    )

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOCUMENTS = ROOT / ".documents"
DEFAULT_PUBLIC = ROOT / "public"
DOCUMENT_MANIFEST_KEY = ".document-deploy-manifest.json"
DOCUMENT_TYPES = (
    "bill-texts",
    "amendments",
    "fiscal-notes",
    "legal-notes",
    "veto-letters",
)


def build_document_manifest(
    documents: Path,
    public: Path,
) -> dict[str, dict[str, object]]:
    roots = [(documents / name, name) for name in DOCUMENT_TYPES]
    manifest = build_manifest(roots)
    for name in ("document-index.json", "bills-with-amendments.txt"):
        path = public / name
        if path.is_file():
            manifest[name] = file_metadata(path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy legislative documents independently")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="capitol-tracker-2027")
    parser.add_argument("--documents", type=Path, default=DEFAULT_DOCUMENTS)
    parser.add_argument("--public", type=Path, default=DEFAULT_PUBLIC)
    parser.add_argument("--distribution-id")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--retain-removed", action="store_true", help="Do not delete PDFs referenced by previously served releases")
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/document-deploy-report.json")
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Allow an empty local PDF archive to delete remotely managed documents",
    )
    parser.add_argument("--remote-manifest", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    arguments = parser.parse_args()

    local = build_document_manifest(arguments.documents, arguments.public)
    pdf_count = sum(1 for key in local if key.lower().endswith(".pdf"))
    if not pdf_count and not arguments.allow_empty:
        raise SystemExit(
            "Refusing document deployment with zero PDFs. "
            "Acquire or restore .documents first, or pass --allow-empty intentionally."
        )
    if arguments.manifest_output:
        arguments.manifest_output.write_text(
            json.dumps(
                {
                    key: {field: value for field, value in item.items() if field != "source"}
                    for key, item in local.items()
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )

    if arguments.remote_manifest:
        remote = json.loads(arguments.remote_manifest.read_text(encoding="utf-8"))
    else:
        remote = (
            {}
            if arguments.dry_run
            else read_remote_manifest(
                arguments.bucket,
                arguments.prefix,
                manifest_key=DOCUMENT_MANIFEST_KEY,
            )
        )

    changed, deleted = diff_manifests(local, remote)
    if arguments.force:
        changed = sorted(local)
    if arguments.retain_removed:
        local = {**remote, **local}
        deleted = []
    changed_bytes = sum(local[key]["bytes"] for key in changed)
    print(
        f"{len(changed)} changed document files "
        f"({changed_bytes / 1024 / 1024:.1f} MiB), {len(deleted)} deleted"
    )
    started = monotonic()
    report = {"status": "planned" if arguments.dry_run else "running", "files": len(local),
              "changedFiles": len(changed), "changedBytes": changed_bytes, "deletedFiles": len(deleted)}
    try:
        if not arguments.dry_run:
            if changed or deleted:
                upload_changed(local, changed, arguments.bucket, arguments.prefix)
                delete_removed(deleted, arguments.bucket, arguments.prefix)
                if arguments.distribution_id:
                    invalidate(arguments.distribution_id, arguments.prefix, changed, deleted)
                upload_manifest(local, arguments.bucket, arguments.prefix, manifest_key=DOCUMENT_MANIFEST_KEY)
            report["status"] = "succeeded"
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        report["seconds"] = round(monotonic() - started, 3)
        arguments.report.parent.mkdir(parents=True, exist_ok=True)
        arguments.report.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
