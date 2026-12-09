"""Publish canonical release files once by content hash; preserve local model layout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

STORAGE_VERSION = 2
DIGEST = re.compile(r'[a-f0-9]{64}')
RELEASE_ID = re.compile(r'[A-Za-z0-9_-]+')


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == raw:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(raw)
        name = temporary.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def relative_file(value):
    if not isinstance(value, str) or not value or '\\' in value or '\0' in value:
        raise ValueError(f'Invalid canonical file path: {value!r}')
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or str(path) != value or value in {'.', 'manifest.json'}:
        raise ValueError(f'Unsafe canonical file path: {value!r}')
    if path.suffix not in {'.json', '.txt'}:
        raise ValueError(f'Unsupported canonical file type: {value!r}')
    return path


def checked_file(root, relative, expected):
    path = root / relative
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'Missing or unsafe canonical object: {relative}')
    if not isinstance(expected, dict) or not isinstance(expected.get('sha256'), str) or not DIGEST.fullmatch(expected['sha256']):
        raise ValueError(f'Invalid canonical checksum: {relative}')
    if type(expected.get('bytes')) is not int or expected['bytes'] < 0:
        raise ValueError(f'Invalid canonical byte count: {relative}')
    if path.stat().st_size != expected['bytes'] or digest(path) != expected['sha256']:
        raise ValueError(f'Canonical object checksum/size mismatch: {relative}')
    return path


def release_identity(pointer, manifest):
    identity = pointer.get('releaseId')
    if not isinstance(identity, str) or not RELEASE_ID.fullmatch(identity) or manifest.get('releaseId') != identity:
        raise ValueError('Canonical pointer/manifest release identity mismatch')
    if not isinstance(manifest.get('files'), dict):
        raise ValueError('Canonical manifest requires a files mapping')
    return identity


def prepare(artifacts, metadata):
    """Return physical deployment files, without copying canonical entity bodies."""
    pointer = json.loads((artifacts / 'current.json').read_text())
    identity = pointer.get('releaseId')
    if not isinstance(identity, str) or not RELEASE_ID.fullmatch(identity):
        raise ValueError('Invalid release ID in current.json')
    if pointer.get('storageVersion', 1) != 1:
        raise ValueError('Published snapshots require --published-snapshot or materialization first')
    root = artifacts / 'releases' / identity
    if not (root / 'manifest.json').is_file():
        raise ValueError(f"Current release is missing its manifest: {identity}")
    manifest = json.loads((root / 'manifest.json').read_text())
    release_identity(pointer, manifest)
    files, entries = {}, {}
    for logical, expected in sorted(manifest['files'].items()):
        relative = relative_file(logical)
        path = checked_file(root, relative, expected)
        object_name = expected['sha256'] + relative.suffix
        object_key = 'data/objects/' + object_name
        files[object_key] = metadata(path)
        entries[logical] = {'sha256': expected['sha256'], 'bytes': expected['bytes'], 'object': '../objects/' + object_name}
    published = {**manifest, 'storageVersion': STORAGE_VERSION, 'files': entries}
    raw = encode(published)
    manifest_hash = hashlib.sha256(raw).hexdigest()
    cache = artifacts / 'publication'
    manifest_path = cache / 'manifests' / f'{manifest_hash}.json'
    write(manifest_path, raw)
    manifest_key = f'data/manifests/{manifest_hash}.json'
    files[manifest_key] = metadata(manifest_path)
    public_pointer = {**pointer, 'storageVersion': STORAGE_VERSION, 'manifest': f'manifests/{manifest_hash}.json', 'manifestSha256': manifest_hash}
    pointer_path = cache / 'current.json'
    write(pointer_path, encode(public_pointer))
    files['data/current.json'] = metadata(pointer_path)
    report = {'storageVersion': STORAGE_VERSION, 'releaseId': identity,
              'logicalFiles': len(entries), 'uniqueObjects': len(files) - 2,
              'logicalBytes': sum(item['bytes'] for item in entries.values()),
              'objectBytes': sum(item['bytes'] for key, item in files.items() if key.startswith('data/objects/')),
              'manifestBytes': len(raw), 'pointerBytes': pointer_path.stat().st_size,
              'manifestSha256': manifest_hash}
    write(artifacts / 'publication-report.json', encode(report))
    # Private local routing index: the preview exposes exact keys, never this file.
    write(cache / 'files.json', encode({'releaseId': identity, 'storageVersion': STORAGE_VERSION, 'files': files}))
    return files


def read_graph(data_root):
    """Validate either public storage layout and resolve logical files to local bodies."""
    pointer = json.loads((data_root / 'current.json').read_text())
    identity = pointer.get('releaseId')
    if not isinstance(identity, str) or not RELEASE_ID.fullmatch(identity):
        raise ValueError('Invalid published release ID')
    version = pointer.get('storageVersion', 1)
    if version == STORAGE_VERSION:
        manifest_hash = pointer.get('manifestSha256')
        if not isinstance(manifest_hash, str) or not DIGEST.fullmatch(manifest_hash):
            raise ValueError('Invalid published manifest checksum')
        relative = f'manifests/{manifest_hash}.json'
        if pointer.get('manifest') != relative:
            raise ValueError('Unsafe published manifest reference')
        manifest_path = data_root / relative
        if manifest_path.is_symlink() or not manifest_path.resolve().is_relative_to(data_root.resolve()) or digest(manifest_path) != manifest_hash:
            raise ValueError('Published manifest checksum mismatch')
    elif version == 1:
        relative = f'releases/{identity}/manifest.json'
        if pointer.get('manifest', relative) != relative:
            raise ValueError('Unsafe legacy manifest reference')
        manifest_path = data_root / relative
        if manifest_path.is_symlink() or not manifest_path.resolve().is_relative_to(data_root.resolve()):
            raise ValueError('Unsafe legacy manifest path')
    else:
        raise ValueError(f'Unsupported publication storage version: {version}')
    manifest = json.loads(manifest_path.read_text())
    release_identity(pointer, manifest)
    if manifest.get('storageVersion', 1) != version:
        raise ValueError('Publication storage version mismatch')
    logical_files, verified = {}, {}
    for logical, expected in manifest['files'].items():
        logical_path = relative_file(logical)
        if version == STORAGE_VERSION:
            checksum = expected.get('sha256', '')
            if not isinstance(checksum, str) or not DIGEST.fullmatch(checksum):
                raise ValueError('Invalid published object checksum')
            name = checksum + logical_path.suffix
            if expected.get('object') != '../objects/' + name:
                raise ValueError('Unsafe published object reference')
            physical = Path('objects') / name
        else:
            physical = Path('releases') / identity / logical_path
        if physical not in verified:
            verified[physical] = checked_file(data_root, physical, expected)
        elif verified[physical].stat().st_size != expected.get('bytes'):
            raise ValueError('Conflicting shared-object metadata')
        logical_files[logical] = verified[physical]
    return pointer, manifest, logical_files


def materialize(data_root, destination):
    """Reconstruct a build-compatible local release from either published layout."""
    pointer, manifest, files = read_graph(data_root)
    if destination.exists():
        raise ValueError('Materialization destination must not already exist')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.materialize-') as temporary:
        tree = Path(temporary) / 'artifacts'
        root = tree / 'releases' / pointer['releaseId']
        root.mkdir(parents=True)
        for logical, source in files.items():
            target = root / logical; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        local_manifest = {key: value for key, value in manifest.items() if key != 'storageVersion'}
        local_manifest['files'] = {logical: {key: value for key, value in item.items() if key != 'object'} for logical, item in manifest['files'].items()}
        write(root / 'manifest.json', encode(local_manifest))
        local_pointer = {key: value for key, value in pointer.items() if key not in {'storageVersion', 'manifestSha256'}}
        local_pointer['manifest'] = f"releases/{pointer['releaseId']}/manifest.json"
        write(tree / 'current.json', encode(local_pointer))
        tree.rename(destination)
    return {'releaseId': pointer['releaseId'], 'files': len(files), 'storageVersion': pointer.get('storageVersion', 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate', 'materialize'])
    parser.add_argument('--data', type=Path, required=True, help='Downloaded public data/ directory')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.command == 'validate':
        pointer, _, files = read_graph(args.data)
        print(json.dumps({'releaseId': pointer['releaseId'], 'files': len(files), 'storageVersion': pointer.get('storageVersion', 1)}))
    else:
        if not args.output: parser.error('materialize requires --output')
        print(json.dumps(materialize(args.data, args.output)))


if __name__ == '__main__':
    main()
