"""Content-addressed hosted versions, separate from mutable publication paths."""
import hashlib
import json
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from packages.interface.persistence import encode, digest_file
from scripts.pipeline.deploy import build_deploy_manifest, file_metadata


def current(store):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "pointer.json"
        if not store.get("current.json", path, optional=True):
            return None
        pointer = json.loads(path.read_text())
        identity = pointer["versionId"]
        return load(store, identity)


def previous(store):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "pointer.json"
        store.get("current.json", path)
        identity = json.loads(path.read_text()).get("previousVersionId")
        if identity is None:
            raise ValueError("No prior successful hosted version is retained")
        return load(store, identity)


def load(store, identity):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "manifest.json"
        if not re.fullmatch(r"[0-9a-f]{64}", identity):
            raise ValueError("Invalid hosted version ID")
        store.get(f"versions/{identity}.json", path)
        if digest_file(path) != identity:
            raise ValueError("Hosted version manifest checksum mismatch")
        manifest = json.loads(path.read_bytes())
        for key, item in manifest["files"].items():
            p = PurePosixPath(key)
            if p.is_absolute() or ".." in p.parts or str(p) != key or "\\" in key or "\0" in key or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
                raise ValueError("Invalid hosted version file")
        return {"versionId": identity, **manifest}


def save(store, workspace, *, configuration, source_snapshot, revision):
    local = build_deploy_manifest(workspace / "build-astro", workspace / ".artifacts")
    for name in ("document-index.json", "bills-with-amendments.txt"):
        path = workspace / "public" / name
        if path.is_file():
            local[name] = file_metadata(path)
    manifest = {"schemaVersion": 1, "files": {key: {k: v for k, v in item.items() if k != "source"} for key, item in local.items()},
                "configuration": configuration, "sourceSnapshot": source_snapshot, "codeRevision": revision}
    raw = encode(manifest)
    identity = hashlib.sha256(raw).hexdigest()
    previous = current(store)
    known = {v["sha256"] for v in previous["files"].values()} if previous else set()
    sources = {v["sha256"]: Path(v["source"]) for v in local.values()}
    pending = sorted(sources.keys() - known)
    def put(digest):
        if digest_file(sources[digest]) != digest:
            raise ValueError("Hosted version source changed during upload")
        store.put(f"objects/{digest}", sources[digest])
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(put, pending))
    if previous is None or previous["versionId"] != identity:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_bytes(raw)
            store.put(f"versions/{identity}.json", path)
    return {"versionId": identity, "uploadObjects": len(pending), "uploadBytes": sum(sources[k].stat().st_size for k in pending)}


def activate(store, version_id):
    previous = current(store)
    if previous and previous["versionId"] == version_id:
        return
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "pointer.json"
        path.write_bytes(encode({"versionId": version_id, "previousVersionId": previous["versionId"] if previous else None}))
        store.put("current.json", path)


def download(store, version, destination):
    destination.mkdir(parents=True, exist_ok=False)
    def get(entry):
        key, item = entry
        path = destination / key
        path.parent.mkdir(parents=True, exist_ok=True)
        store.get(f"objects/{item['sha256']}", path)
        if path.stat().st_size != item["bytes"] or digest_file(path) != item["sha256"]:
            raise ValueError(f"Hosted version object checksum mismatch: {key}")
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(get, version["files"].items()))
