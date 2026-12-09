"""Remove superseded HTTP blobs from the latest working snapshot, never remote history."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def prune(root):
    obsolete = []
    for index in root.rglob('index.json'):
        records = json.loads(index.read_text())
        if not isinstance(records, dict):
            raise ValueError(f'Invalid cache index: {index}')
        objects = index.parent / 'objects'
        keep = set()
        for record in records.values():
            relative = Path(record['path'])
            path = index.parent / relative
            if relative.is_absolute() or '..' in relative.parts or len(relative.parts) != 2 or relative.parts[0] != 'objects' or not re.fullmatch(r'[a-f0-9]{64}\.json', relative.name) or path.is_symlink() or not path.is_file():
                raise ValueError(f'Invalid or missing indexed cache object: {path}')
            keep.add(path)
        for path in objects.glob('*.json'):
            if path not in keep and not path.is_symlink() and re.fullmatch(r'[a-f0-9]{64}\.json', path.name):
                obsolete.append(path)
    # Finish validation before deleting anything. Other snapshot/source files stay intact.
    saved = sum(path.stat().st_size for path in obsolete)
    for path in obsolete:
        path.unlink()
    return {'removedObjects': len(obsolete), 'removedBytes': saved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / 'packages/interface/state/http')
    parser.add_argument('--report', type=Path, default=ROOT / '.artifacts/cache-prune-report.json')
    args = parser.parse_args()
    result = prune(args.cache)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + '\n')
    print(f"Removed {result['removedObjects']} superseded cache blobs ({result['removedBytes']} bytes)")


if __name__ == '__main__':
    main()
