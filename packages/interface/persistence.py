"""Persist source/PDF snapshots separately from public site deployment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from time import monotonic

from packages.data.source_validate import validate_sources
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DIGEST = re.compile(r"[0-9a-f]{64}")


def encode(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def session_identity(config: Path) -> dict[str, int]:
    session = load_session_config(config)
    return {"sessionId": session.session_id, "sessionOrdinal": session.session_ordinal,
            "legislatureOrdinal": session.legislature_ordinal, "sessionYear": session.session_year}


def check_sources(state: Path, documents: Path, identity: dict[str, int]) -> None:
    errors = validate_sources(state, documents, identity["sessionId"])
    if errors:
        raise ValueError("Incomplete source snapshot: " + "; ".join(errors[:10]))


def inventory(state: Path, documents: Path, identity: dict[str, int]) -> tuple[dict, dict[str, Path]]:
    check_sources(state, documents, identity)
    files, sources = {}, {}
    for namespace, root in (("state", state), ("documents", documents)):
        if root.is_symlink() or not root.is_dir():
            raise ValueError(f"Snapshot root must be a real directory: {root}")
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Snapshot cannot contain symlinks: {path}")
            if not path.is_file() or path.name == ".DS_Store":
                continue
            key = f"{namespace}/{path.relative_to(root).as_posix()}"
            digest = digest_file(path)
            files[key] = {"sha256": digest, "bytes": path.stat().st_size}
            sources[digest] = path
    return {"schemaVersion": 1, "session": identity, "files": files}, sources


def validate_manifest(manifest: Any, identity: dict[str, int]) -> dict:
    if not isinstance(manifest, dict) or manifest.get("schemaVersion") != 1 or manifest.get("session") != identity:
        raise ValueError("Snapshot schema or source session does not match")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("Snapshot files must be a nonempty object")
    for key, item in files.items():
        path = PurePosixPath(key)
        if (path.is_absolute() or len(path.parts) < 2 or path.parts[0] not in {"state", "documents"}
                or ".." in path.parts or str(path) != key or "\\" in key or "\0" in key):
            raise ValueError(f"Unsafe snapshot path: {key!r}")
        if (not isinstance(item, dict) or not isinstance(item.get("sha256"), str)
                or not DIGEST.fullmatch(item["sha256"]) or type(item.get("bytes")) is not int or item["bytes"] < 0):
            raise ValueError(f"Invalid snapshot metadata: {key}")
    return manifest


class S3Store:
    def __init__(self, bucket: str, prefix: str, *, client: Any = None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]+", bucket):
            raise ValueError("Invalid S3 bucket")
        if (not prefix or prefix.startswith("/") or any(part in {"", ".", ".."} for part in prefix.split("/"))
                or not re.fullmatch(r"[A-Za-z0-9_./-]+", prefix)):
            raise ValueError("Use an explicit nonempty S3 source-state prefix")
        self.bucket, self.prefix = bucket, prefix
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.session.Session().client("s3", config=Config(
                max_pool_connections=16, retries={"mode": "standard", "max_attempts": 4},
                connect_timeout=15, read_timeout=60,
            ))
        self.client = client

    def get(self, key: str, destination: Path, *, optional: bool = False) -> bool:
        from botocore.exceptions import ClientError
        from boto3.s3.transfer import TransferConfig
        try:
            self.client.download_file(self.bucket, f"{self.prefix}/{key}", str(destination),
                                      Config=TransferConfig(use_threads=False))
        except ClientError as error:
            if optional and error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey"}:
                return False
            raise
        return True

    def put(self, key: str, source: Path) -> None:
        from boto3.s3.transfer import TransferConfig
        self.client.upload_file(str(source), self.bucket, f"{self.prefix}/{key}",
                                ExtraArgs={"ServerSideEncryption": "AES256", "CacheControl": "no-store"},
                                Config=TransferConfig(use_threads=False))


def current_snapshot(store: Any, scratch: Path, identity: dict[str, int]) -> tuple[str | None, dict | None]:
    pointer = scratch / "pointer.json"
    if not store.get("current.json", pointer, optional=True):
        return None, None
    value = json.loads(pointer.read_bytes())
    snapshot_id = value.get("snapshotId") if isinstance(value, dict) else None
    if not isinstance(snapshot_id, str) or not DIGEST.fullmatch(snapshot_id):
        raise ValueError("Invalid source snapshot pointer")
    path = scratch / "manifest.json"
    store.get(f"snapshots/{snapshot_id}.json", path)
    if digest_file(path) != snapshot_id:
        raise ValueError("Source snapshot manifest checksum mismatch")
    return snapshot_id, validate_manifest(json.loads(path.read_bytes()), identity)


def publish(store: Any, state: Path, documents: Path, identity: dict[str, int], *, dry_run: bool = False) -> dict:
    manifest, sources = inventory(state, documents, identity)
    raw = encode(manifest)
    snapshot_id = hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory(prefix="capitol-persist-") as directory:
        scratch = Path(directory)
        previous_id, previous = current_snapshot(store, scratch, identity)
        known = {item["sha256"] for item in previous["files"].values()} if previous else set()
        pending = sorted(sources.keys() - known)
        report = {"snapshotId": snapshot_id, "files": len(manifest["files"]),
                  "uploadObjects": len(pending), "uploadBytes": sum(sources[key].stat().st_size for key in pending),
                  "unchanged": previous_id == snapshot_id, "dryRun": dry_run}
        if dry_run or previous_id == snapshot_id:
            return report
        def upload(digest: str) -> None:
            # Reject inputs modified after inventory rather than publish an invalid snapshot.
            source = sources[digest]
            if digest_file(source) != digest:
                raise ValueError(f"Source changed during persistence: {source}")
            store.put(f"objects/{digest}", source)
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(upload, pending))
        path = scratch / "new-manifest.json"
        path.write_bytes(raw)
        store.put(f"snapshots/{snapshot_id}.json", path)
        path = scratch / "new-pointer.json"
        path.write_bytes(encode({"snapshotId": snapshot_id, "previousSnapshotId": previous_id}))
        store.put("current.json", path)
        return report


def restore(store: Any, destination: Path, identity: dict[str, int], *, snapshot_id: str | None = None) -> dict:
    # A single directory rename exposes both verified roots together. Existing local
    # archives are never merged or overwritten by a restore.
    if destination.exists() or destination.is_symlink():
        raise ValueError("Restore destination must not exist")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".capitol-restore-", dir=destination.parent) as directory:
        scratch = Path(directory)
        if snapshot_id is None:
            snapshot_id, manifest = current_snapshot(store, scratch, identity)
        else:
            if not DIGEST.fullmatch(snapshot_id):
                raise ValueError("Invalid source snapshot ID")
            path = scratch / "manifest.json"
            store.get(f"snapshots/{snapshot_id}.json", path)
            if digest_file(path) != snapshot_id:
                raise ValueError("Source manifest checksum mismatch")
            manifest = validate_manifest(json.loads(path.read_bytes()), identity)
        if manifest is None:
            raise FileNotFoundError("No persisted source snapshot exists")
        tree, objects = scratch / "tree", scratch / "objects"
        tree.mkdir()
        objects.mkdir()
        unique = {}
        for key, item in manifest["files"].items():
            if item["sha256"] in unique and unique[item["sha256"]]["bytes"] != item["bytes"]:
                raise ValueError(f"Inconsistent source object size: {key}")
            unique[item["sha256"]] = item

        def download(item: dict) -> None:
            blob = objects / item["sha256"]
            store.get(f"objects/{item['sha256']}", blob)
            if blob.stat().st_size != item["bytes"] or digest_file(blob) != item["sha256"]:
                raise ValueError(f"Source object checksum/size mismatch: {item['sha256']}")

        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(download, unique.values()))
        for key, item in manifest["files"].items():
            blob = objects / item["sha256"]
            target = tree / key
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(blob, target)
        check_sources(tree / "state", tree / "documents", identity)
        os.replace(tree, destination)
        return {"snapshotId": snapshot_id, "files": len(manifest["files"]), "destination": str(destination)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["publish", "restore"])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--state", type=Path, default=ROOT / "packages/interface/state")
    parser.add_argument("--documents", type=Path, default=ROOT / ".documents")
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/source-state-report.json")
    args = parser.parse_args()
    if args.action == "restore" and (args.destination is None or args.dry_run):
        parser.error("restore requires --destination and does not accept --dry-run")
    started = monotonic()
    report = {"status": "running", "action": args.action}
    try:
        store, identity = S3Store(args.bucket, args.prefix), session_identity(args.session_config)
        if args.action == "publish":
            result = publish(store, args.state, args.documents, identity, dry_run=args.dry_run)
        else:
            result = restore(store, args.destination, identity)
        report.update(result, status="planned" if args.dry_run else "succeeded")
        print(json.dumps(report, indent=2))
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        report["seconds"] = round(monotonic() - started, 3)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_bytes(encode(report))


if __name__ == "__main__":
    main()
