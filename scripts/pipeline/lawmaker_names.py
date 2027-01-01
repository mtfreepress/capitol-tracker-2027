"""Export active tracker names for transcription. Python 3, no project dependencies."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import urlopen


def download(url):
    with urlopen(url, timeout=30) as response:
        return response.read()


def verified(read, path, digest):
    raw = read(path)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Checksum mismatch for {path}")
    return json.loads(raw)


def load_index(base, read=download):
    root = base.rstrip("/") + "/data/"
    pointer = json.loads(read(root + "current.json"))
    digest = pointer["manifestSha256"]
    if pointer["storageVersion"] != 2 or pointer["manifest"] != f"manifests/{digest}.json":
        raise ValueError("Unexpected tracker storage format")
    manifest = verified(read, root + pointer["manifest"], digest)
    if manifest["releaseId"] != pointer["releaseId"]:
        raise ValueError("Release mismatch")
    entry = manifest["files"]["data/indexes/lawmakers.json"]
    digest = entry["sha256"]
    if entry["object"] != f"../objects/{digest}.json":
        raise ValueError("Unexpected lawmaker index path")
    return verified(read, root + f"objects/{digest}.json", digest)


def active_names(index, chamber=None):
    names = sorted({row["name"].strip() for row in index if row["isActive"] is True
                    and (not chamber or row["chamber"] == chamber)})
    if not names or not names[0]:
        raise ValueError("Missing active lawmaker names")
    return names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base", help="Published tracker URL, including the tracker prefix")
    source.add_argument("--index", type=Path, help="Local canonical data/indexes/lawmakers.json")
    parser.add_argument("--chamber", choices=["house", "senate"])
    args = parser.parse_args()
    index = load_index(args.base) if args.base else json.loads(args.index.read_bytes())
    json.dump(active_names(index, args.chamber), sys.stdout, ensure_ascii=False, indent=2)
    print()
