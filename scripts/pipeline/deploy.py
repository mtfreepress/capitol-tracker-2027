from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(roots: Iterable[tuple[Path, str]]) -> dict[str, dict[str, Any]]:
    manifest: dict[str, dict[str, Any]] = {}
    for root, prefix in roots:
        if not root.exists():
            continue
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix()
            key = "/".join(part.strip("/") for part in (prefix, relative) if part.strip("/"))
            manifest[key] = {
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
                "contentType": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "source": str(path),
            }
    return manifest


def build_deploy_manifest(site: Path, artifacts: Path) -> dict[str, dict[str, Any]]:
    manifest = build_manifest(((site, ""),))
    pointer_path = artifacts / "current.json"
    if not pointer_path.exists():
        return manifest

    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    release_id = pointer["releaseId"]
    pointer_key = "data/current.json"
    manifest[pointer_key] = {
        "sha256": sha256(pointer_path),
        "bytes": pointer_path.stat().st_size,
        "contentType": "application/json",
        "source": str(pointer_path),
    }
    manifest.update(
        build_manifest(
            ((
                artifacts / "releases" / release_id,
                f"data/releases/{release_id}",
            ),)
        )
    )
    return manifest


def diff_manifests(
    local: dict[str, dict[str, Any]],
    remote: dict[str, dict[str, Any]],
) -> tuple[list[str], list[str]]:
    changed = sorted(
        key
        for key, item in local.items()
        if key not in remote or item["sha256"] != remote[key].get("sha256")
    )
    deleted = sorted(key for key in remote if key not in local)
    return changed, deleted


def run(command: list[str], *, capture: bool = False, check: bool = True) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command))
    return subprocess.run(
        command,
        check=check,
        text=True,
        capture_output=capture,
    )


def read_remote_manifest(
    bucket: str,
    prefix: str,
    *,
    manifest_key: str = ".deploy-manifest.json",
) -> dict[str, dict[str, Any]]:
    uri = f"s3://{bucket}/{prefix.strip('/')}/{manifest_key}"
    result = run(["aws", "s3", "cp", uri, "-"], capture=True, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return {}
    return json.loads(result.stdout)


def cache_control(key: str) -> str:
    if "/releases/" in key or "_next/static/" in key:
        return "public,max-age=31536000,immutable"
    if "_next/data/" in key and key.endswith(".json"):
        return "public,max-age=120"
    if "bill-actions/" in key and key.endswith(".json"):
        return "public,max-age=120"
    if key.endswith((".html", "current.json", "manifest.json", ".txt")):
        return "public,max-age=0,must-revalidate"
    return "public,max-age=3600"


def upload_changed(
    manifest: dict[str, dict[str, Any]],
    changed: list[str],
    bucket: str,
    prefix: str,
) -> None:
    for key in changed:
        item = manifest[key]
        destination = f"s3://{bucket}/{prefix.strip('/')}/{key}"
        run(
            [
                "aws",
                "s3",
                "cp",
                item["source"],
                destination,
                "--only-show-errors",
                "--content-type",
                item["contentType"],
                "--cache-control",
                cache_control(key),
            ]
        )


def delete_removed(keys: list[str], bucket: str, prefix: str) -> None:
    for start in range(0, len(keys), 1000):
        batch = keys[start : start + 1000]
        payload = {
            "Objects": [{"Key": f"{prefix.strip('/')}/{key}"} for key in batch],
            "Quiet": True,
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as file:
            json.dump(payload, file)
            file.flush()
            run(
                [
                    "aws",
                    "s3api",
                    "delete-objects",
                    "--bucket",
                    bucket,
                    "--delete",
                    f"file://{file.name}",
                ]
            )


def upload_manifest(
    manifest: dict[str, dict[str, Any]],
    bucket: str,
    prefix: str,
    *,
    manifest_key: str = ".deploy-manifest.json",
) -> None:
    public_manifest = {
        key: {field: value for field, value in item.items() if field != "source"}
        for key, item in manifest.items()
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as file:
        json.dump(public_manifest, file, sort_keys=True, separators=(",", ":"))
        file.flush()
        run(
            [
                "aws",
                "s3",
                "cp",
                file.name,
                f"s3://{bucket}/{prefix.strip('/')}/{manifest_key}",
                "--only-show-errors",
                "--cache-control",
                "no-store",
                "--content-type",
                "application/json",
            ]
        )


def invalidate(distribution_id: str, prefix: str, changed: list[str], deleted: list[str]) -> None:
    paths = sorted(
        {
            f"/{prefix.strip('/')}/{key}"
            for key in changed + deleted
            if key.endswith((".html", "current.json", "manifest.json", ".txt"))
            or key == "document-index.json"
        }
    )
    for start in range(0, len(paths), 1000):
        run(
            [
                "aws",
                "cloudfront",
                "create-invalidation",
                "--distribution-id",
                distribution_id,
                "--paths",
                *paths[start : start + 1000],
            ]
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Content-addressed Capitol Tracker deployment")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="capitol-tracker-2027")
    parser.add_argument("--site", type=Path, default=ROOT / "build")
    parser.add_argument("--artifacts", type=Path, default=ROOT / ".artifacts")
    parser.add_argument("--distribution-id")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--remote-manifest", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    arguments = parser.parse_args()

    local = build_deploy_manifest(arguments.site, arguments.artifacts)
    if arguments.manifest_output:
        public_manifest = {
            key: {field: value for field, value in item.items() if field != "source"}
            for key, item in local.items()
        }
        arguments.manifest_output.write_text(
            json.dumps(public_manifest, sort_keys=True, separators=(",", ":")),
            encoding="utf-8",
        )
    if arguments.remote_manifest:
        remote = json.loads(arguments.remote_manifest.read_text(encoding="utf-8"))
    else:
        remote = {} if arguments.dry_run else read_remote_manifest(arguments.bucket, arguments.prefix)
    changed, deleted = diff_manifests(local, remote)
    changed_bytes = sum(local[key]["bytes"] for key in changed)
    print(
        f"{len(changed)} changed files ({changed_bytes / 1024 / 1024:.1f} MiB), "
        f"{len(deleted)} deleted files"
    )
    if arguments.dry_run:
        return
    upload_changed(local, changed, arguments.bucket, arguments.prefix)
    delete_removed(deleted, arguments.bucket, arguments.prefix)
    upload_manifest(local, arguments.bucket, arguments.prefix)
    if arguments.distribution_id and (changed or deleted):
        invalidate(arguments.distribution_id, arguments.prefix, changed, deleted)


if __name__ == "__main__":
    main()
