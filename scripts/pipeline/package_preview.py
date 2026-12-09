"""Package the checked standalone Astro preview for optional staging; never deploy."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.pipeline.verify_astro import verify


def main():
    # Recheck actual output instead of trusting an old successful parity report.
    report = verify(ROOT)
    if report['status'] != 'succeeded':
        raise SystemExit(json.dumps(report, indent=2))
    if report['fallbackPages'] or not report['standalone']:
        raise SystemExit('Refusing standalone packaging with unmigrated routes')
    output = ROOT / '.deploy-stage/mixed-preview'
    shutil.rmtree(output, ignore_errors=True)
    shutil.copytree(ROOT / 'build-astro', output)
    # PDFs/indexes remain owned by the independent document deployment.
    print(f'Packaged release {report["releaseId"]} at {output}')
    print('Complete standalone Astro export; deploy this directory with --site. PDFs remain separate.')


if __name__ == '__main__':
    main()
