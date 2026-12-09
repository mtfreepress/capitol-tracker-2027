"""Build the internal repository and compare every source projection losslessly."""
import argparse
import csv
import json
import sys
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from packages.data.relationships import Repository, build_repository
from packages.interface.session import load_session_config


def verify(state, session_config, model, report):
    config = load_session_config(session_config)
    result = build_repository(state, config.session_id, model,
              roster_path=config.input_files.get('lawmakerRoster'),
              committees_path=config.input_files.get('committees', ROOT / 'inputs/committees/committees.csv'))
    repo = Repository(model)
    started = monotonic()
    checked = 0
    try:
        bindings = repo.bindings
        inputs = {label: Path(path) for path, label in bindings['inputs'].items()}
        for (label,) in repo.db.execute('SELECT path FROM roots ORDER BY path').fetchall():
            path = inputs[label] if label.startswith('input/') else Path(bindings['state']) / label.removeprefix('state/')
            with path.open(encoding='utf-8', newline='') as source:
                expected = list(csv.DictReader(source)) if path.suffix == '.csv' else json.load(source)
            actual = repo.read(path)
            if actual != expected: raise ValueError(f'Lossy relationship projection: {label}')
            checked += 1
        result.update(status='succeeded', comparedSourceViews=checked,
                      comparisonSeconds=round(monotonic() - started, 3))
    finally:
        repo.close()
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=ROOT / 'packages/interface/state')
    parser.add_argument('--session-config', type=Path, default=ROOT / 'config/session.json')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.state, args.session_config, args.model, args.report)
    print(json.dumps({k: v for k, v in result.items() if k != 'unresolvedSourceIdentities'}, indent=2))
