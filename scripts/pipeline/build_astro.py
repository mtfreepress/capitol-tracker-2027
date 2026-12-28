"""Build the local Astro migrated routes alongside the Next reference export."""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT))
from scripts.pipeline.verify_pages import check_pages, configured_base_path, release_document_index
from scripts.pipeline.crawlers import prepare as prepare_crawlers
from scripts.pipeline.verify_metadata import check_metadata


def finish_compatibility_routes(output):
    # Astro reserves /404 for 404.html. Keep the pre-existing custom /404/
    # index too, using only Astro-rendered output (never the Next reference).
    source = output / 'compat-errors/custom-404/index.html'
    if not source.is_file():
        raise ValueError('Missing Astro custom 404 compatibility output')
    target = output / '404/index.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    source.replace(target)
    shutil.rmtree(output / 'compat-errors')


def stabilize_islands(output):
    """Give React islands page-local identifiers independent of SSR task order."""
    for path in output.rglob('*.html'):
        text = path.read_text()
        prefixes = {}
        def island(match):
            tag = match[0]
            prefix = re.search(r'prefix="(r\d+)"', tag)
            if prefix:
                old = prefix[1]
                new = prefixes.setdefault(old, f'r{len(prefixes)}')
                tag = tag.replace(f'prefix="{old}"', f'prefix="{new}"')
            tag = re.sub(r' uid="[^"]*"', '', tag)
            identity = hashlib.sha256(tag.encode()).hexdigest()[:16]
            return tag.replace('<astro-island', f'<astro-island uid="{identity}"', 1)
        text = re.sub(r'<astro-island\b[^>]*>', island, text)
        # React useId output, if present, must agree with the hydration prefix.
        text = re.sub(r'([_:])(r\d+)(?=R)', lambda m: m[1] + prefixes.get(m[2], m[2]), text)
        path.write_text(text)


def main():
    started = monotonic()
    artifacts = ROOT / '.artifacts'
    report_path = artifacts / 'astro-build-report.json'
    report = {'status': 'running', 'scope': 'full-site', 'deployed': False}
    artifacts.mkdir(exist_ok=True)
    report_path.write_text(json.dumps(report) + '\n')
    (artifacts / 'astro-parity-report.json').unlink(missing_ok=True)
    try:
        report['releaseId'] = json.loads((artifacts / 'current.json').read_text())['releaseId']
        subprocess.run([sys.executable, '-m', 'packages.data.validate'], cwd=ROOT, check=True)
        subprocess.run(['node', 'scripts/generate-runtime-indexes.mjs'], cwd=ROOT, check=True)
        public = artifacts / 'astro-public'
        shutil.rmtree(public, ignore_errors=True)
        excluded = {'bill-texts', 'amendments', 'fiscal-notes', 'legal-notes', 'veto-letters',
                    'document-index.json', 'bills-with-amendments.txt', '.DS_Store'}
        shutil.copytree(ROOT / 'public', public, ignore=lambda directory, names: {
            name for name in names if name in excluded or (Path(directory) / name).is_symlink()
        })
        render_started = monotonic()
        report['preparationSeconds'] = round(render_started - started, 3)
        subprocess.run(['npm', 'exec', '--', 'astro', 'build'], cwd=ROOT, check=True,
                       env={**os.environ, 'ASTRO_TELEMETRY_DISABLED': '1'})
        finish_compatibility_routes(ROOT / 'build-astro')
        stabilize_islands(ROOT / 'build-astro')
        report['crawlers'] = prepare_crawlers(ROOT / 'build-astro', configured_base_path(ROOT),
                                             production=os.environ.get('CAPITOL_DEPLOY_ENV') == 'production')
        session = json.loads((ROOT / 'config/session.json').read_text())
        metadata = check_metadata(ROOT / 'build-astro', configured_base_path(ROOT),
                                  production=os.environ.get('CAPITOL_DEPLOY_ENV') == 'production',
                                  feature_image=session['featureImage'])
        (artifacts / 'metadata-report.json').write_text(json.dumps(metadata, indent=2) + '\n')
        report['metadataChecks'] = metadata
        if metadata['errors']:
            raise ValueError('Publication metadata checks failed: ' + json.dumps(metadata['errors'][:10]))
        report['renderSeconds'] = round(monotonic() - render_started, 3)
        checks_started = monotonic()
        with tempfile.TemporaryDirectory(prefix='astro-build-check-', dir=artifacts) as directory:
            temporary = Path(directory)
            (temporary / 'build').symlink_to(ROOT / 'build-astro', target_is_directory=True)
            (temporary / '.documents').symlink_to(ROOT / '.documents', target_is_directory=True)
            report['pageChecks'], _ = check_pages(temporary, configured_base_path(ROOT), release_document_index(ROOT))
            if report['pageChecks']['errors']:
                raise ValueError('Standalone Astro page checks failed: ' + json.dumps(report['pageChecks']['errors'][:10]))
        report['checkSeconds'] = round(monotonic() - checks_started, 3)
        files = [path for path in (ROOT / 'build-astro').rglob('*') if path.is_file()]
        report.update(status='succeeded', bytes=sum(path.stat().st_size for path in files), files=len(files))
    except BaseException as error:
        report.update(status='failed', error=str(error))
        raise
    finally:
        report['seconds'] = round(monotonic() - started, 3)
        report_path.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
