from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from packages.data import publication


def file_metadata(path: Path) -> dict[str, Any]:
    return {
        "sha256": sha256(path),
        "bytes": path.stat().st_size,
        "contentType": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        "source": str(path),
    }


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
            manifest[key] = file_metadata(path)
    return manifest


def build_deploy_manifest(site: Path, artifacts: Path, *, published_snapshot=False) -> dict[str, dict[str, Any]]:
    if not (site / "index.html").is_file():
        raise ValueError(f"Refusing site deployment without a built index.html: {site}")
    if not (artifacts / "current.json").is_file():
        raise ValueError(f"Refusing site deployment without a release pointer: {artifacts / 'current.json'}")
    if published_snapshot:
        if artifacts.resolve() != (site / "data").resolve():
            raise ValueError("Published snapshot must contain its data/ directory")
        publication.read_graph(artifacts)
        return build_manifest(((site, ""),))
    manifest = build_manifest(((site, ""),))
    if any(key.startswith("data/") for key in manifest):
        raise ValueError("Build must not embed public canonical data; deploy it from artifacts")
    manifest.update(publication.prepare(artifacts, file_metadata))
    return manifest


def immutable_canonical(key):
    return key.startswith(("data/objects/", "data/manifests/", "data/releases/"))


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
    if result.returncode != 0:
        # Only an absent object means this is the first deployment. Credentials,
        # permission and transport failures must never authorize a fresh deploy.
        if re.search(r"\((?:404|NoSuchKey)\)", result.stderr or ""):
            return {}
        raise RuntimeError(f"Unable to read remote deployment manifest: {result.stderr.strip()}")
    manifest = json.loads(result.stdout)
    if not isinstance(manifest, dict):
        raise ValueError("Remote deployment manifest must be an object")
    return manifest


def cache_control(key: str) -> str:
    if immutable_canonical(key) or "/releases/" in key or "_next/static/" in key or key.startswith("_astro/"):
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
    # Publish the pointer only after all of the files it references are present.
    client = transfer = None
    if os.environ.get("CAPITOL_SDK_UPLOADS") == "1":
        import boto3
        from boto3.s3.transfer import TransferConfig
        client = boto3.client("s3")
        transfer = TransferConfig(use_threads=False)
    def upload(key):
        item = manifest[key]
        destination = f"s3://{bucket}/{prefix.strip('/')}/{key}"
        if client is not None:
            client.upload_file(item["source"], bucket, f"{prefix.strip('/')}/{key}",
                               ExtraArgs={"ContentType": item["contentType"], "CacheControl": cache_control(key), "ServerSideEncryption": "AES256"}, Config=transfer)
            return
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
    regular = [key for key in sorted(changed) if key != "data/current.json"]
    manifests = [key for key in regular if key.startswith("data/manifests/") or (key.startswith("data/releases/") and key.endswith("/manifest.json"))]
    dependencies = [key for key in regular if not key.endswith(".html") and key not in manifests]
    pages = [key for key in regular if key.endswith(".html")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        # Every immutable script/JSON dependency must exist before HTML can
        # reference it, including while CloudFront serves a mixed generation.
        list(pool.map(upload, dependencies))
        list(pool.map(upload, manifests))
        list(pool.map(upload, pages))
    if "data/current.json" in changed:
        upload("data/current.json")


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
            if not immutable_canonical(key) and (key.endswith((".html", "current.json", "manifest.json", ".txt"))
            or key == "document-index.json"
            or key.lower().endswith(".pdf"))
        }
    )
    # Website origins cache the requested directory URL, not just index.html.
    paths = sorted(set(paths) | {path[:-10] for path in paths if path.endswith("index.html")})
    if len(paths) > 100:
        paths = [f"/{prefix.strip('/')}/*"]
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


def deploy_site(arguments: argparse.Namespace, report: dict[str, Any]) -> None:
    local = build_deploy_manifest(arguments.site, arguments.artifacts, published_snapshot=getattr(arguments, "published_snapshot", False))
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
    if getattr(arguments, "force", False):
        changed = sorted(local)
    objects = [key for key in local if key.startswith("data/objects/")]
    changed_keys = set(changed)
    uploaded = [key for key in objects if key in changed_keys]
    report["canonical"] = {"objects": len(objects), "uploadedObjects": len(uploaded),
                           "uploadedObjectBytes": sum(local[key]["bytes"] for key in uploaded),
                           "reusedObjects": len(objects) - len(uploaded),
                           "uploadedManifestBytes": sum(local[key]["bytes"] for key in changed if key.startswith("data/manifests/"))}
    # Old pointers, open browser tabs and retained hosted versions may still use
    # these immutable keys. Garbage collection requires a separate reachability pass.
    retained = {key: value for key, value in remote.items() if immutable_canonical(key)}
    deleted = [key for key in deleted if key not in retained]
    local = {**retained, **local}
    if getattr(arguments, "retain_removed", False):
        local = {**remote, **local}
        deleted = []
    changed_bytes = sum(local[key]["bytes"] for key in changed)
    print(
        f"{len(changed)} changed files ({changed_bytes / 1024 / 1024:.1f} MiB), "
        f"{len(deleted)} deleted files"
    )
    report.update({
        "files": len(local),
        "bytes": sum(item["bytes"] for item in local.values()),
        "changedFiles": len(changed),
        "changedBytes": changed_bytes,
        "deletedFiles": len(deleted),
    })
    if arguments.dry_run:
        report["status"] = "planned"
        return
    if changed or deleted:
        upload_changed(local, changed, arguments.bucket, arguments.prefix)
        delete_removed(deleted, arguments.bucket, arguments.prefix)
        if arguments.distribution_id:
            invalidate(arguments.distribution_id, arguments.prefix, changed, deleted)
        upload_manifest(local, arguments.bucket, arguments.prefix)
    report["status"] = "succeeded"


def main() -> None:
    started = monotonic()
    parser = argparse.ArgumentParser(description="Content-addressed Capitol Tracker deployment")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="capitol-tracker-2027")
    parser.add_argument("--site", type=Path, default=ROOT / "build")
    parser.add_argument("--artifacts", type=Path, default=ROOT / ".artifacts")
    parser.add_argument("--distribution-id")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--published-snapshot", action="store_true", help="Restore exact retained public paths, including legacy releases")
    parser.add_argument("--force", action="store_true", help="Restore every local file despite last-successful remote hashes")
    parser.add_argument("--retain-removed", action="store_true", help="Retain old routes/assets/releases needed for recovery")
    parser.add_argument("--remote-manifest", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts" / "deploy-report.json")
    arguments = parser.parse_args()
    report = {"status": "running", "dryRun": arguments.dry_run}
    arguments.report.parent.mkdir(parents=True, exist_ok=True)
    arguments.report.write_text(json.dumps(report) + "\n", encoding="utf-8")
    try:
        deploy_site(arguments, report)
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        report["seconds"] = round(monotonic() - started, 3)
        arguments.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
