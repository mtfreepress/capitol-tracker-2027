"""Compare the local Astro pilot with the measured Next export of the same release."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.pipeline.verify_pages import Page, check_pages, configured_base_path, release_document_index, route_for, snapshot


class IslandPage(Page):
    def __init__(self, capture_body=False):
        super().__init__()
        self.capture_body = capture_body
        self.island_props_bytes = []
        self.table_count = 0
        self._island_styles = None
        self.duplicate_island_styles = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == 'body' and self.capture_body:
            self._main += 1
        if tag == 'table' and self._main:
            self.table_count += 1
        if tag == 'style' and self._island_styles is not None:
            name = dict(attrs).get('data-emotion')
            if name:
                if name in self._island_styles:
                    self.duplicate_island_styles.append(name)
                self._island_styles.add(name)
        if tag == 'astro-island':
            self._island_styles = set()
            self.island_props_bytes.append(len(dict(attrs).get('props', '').encode()))

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag == 'body' and self.capture_body:
            self._main = max(0, self._main - 1)
        if tag == 'astro-island':
            self._island_styles = None



LANDING_ROUTES = {'/': 'index', '/all-bills/': 'all-bills', '/house/': 'house', '/senate/': 'senate', '/governor/': 'governor'}

STATIC_ROUTES = {'/participation/': 'participation/index.html', '/404/': '404/index.html', '/404.html': '404.html', '/_not-found/': '_not-found/index.html'}

FAMILIES = {'bills': (2, 16_384), 'lawmakers': (1, 16_384), 'committees': (None, 16_384), 'calendar': (None, 16_384), 'landing': (None, 16_384), 'reports': (None, 16_384), 'bill-cards': (1, 16_384), 'lawmaker-cards': (0, 16_384), 'static': (None, 16_384)}


def read_pages(build):
    pages = {}
    for path in sorted(build.rglob('*.html')):
        route = route_for(path, build)
        page = IslandPage(capture_body=route.startswith(('/bill-cards/', '/lawmaker-cards/')) or route in ['/404.html', '/_not-found/'])
        page.feed(path.read_text())
        pages[route] = page
    return pages


def semantics(pages, build, base_path, release_id):
    result = snapshot(pages, base_path, release_id, sorted(pages))['pages']
    for page in result.values():
        # Bundlers name identical image assets differently. Compare their bytes
        # and alt text, retaining all text, route, link and heading comparisons.
        for image in page['images']:
            if image['src'].startswith('{site}/'):
                relative = unquote(urlsplit(image['src'][len('{site}/'):]).path)
                target = (build / relative).resolve()
                if not target.is_relative_to(build.resolve()):
                    raise ValueError('Image path escapes the build')
                image['src'] = 'sha256:' + hashlib.sha256(target.read_bytes()).hexdigest()
    return result


def verify(workspace=ROOT):
    artifacts = workspace / '.artifacts'
    release_id = json.loads((artifacts / 'current.json').read_text())['releaseId']
    for name in ['build-report.json', 'astro-build-report.json']:
        report = json.loads((artifacts / name).read_text())
        if report.get('status') != 'succeeded' or report.get('releaseId') != release_id:
            raise ValueError('Run build:measured and build:astro for the current release before comparing renderers')
    base_path = configured_base_path(workspace)
    reference, pilot = workspace / 'build', workspace / 'build-astro'
    next_pages, astro_pages = read_pages(reference), read_pages(pilot)
    expected = semantics(next_pages, reference, base_path, release_id)
    actual = semantics(astro_pages, pilot, base_path, release_id)
    errors = []
    if not expected or expected.keys() != actual.keys():
        errors.append('Migrated route inventory changed or is empty')
    for family in FAMILIES:
        if family in ['landing', 'static']:
            for route in LANDING_ROUTES if family == 'landing' else STATIC_ROUTES:
                if route not in expected:
                    errors.append(f'{route}: reference landing page is missing')
            continue
        if not any(route.startswith(f'/{family}/') for route in expected):
            errors.append(f'{family}: reference route inventory is empty')
    for route, page in expected.items():
        for field, value in page.items():
            if actual.get(route, {}).get(field) != value:
                errors.append(f'{route}: {field} changed')
    max_props_bytes = max((size for page in astro_pages.values() for size in page.island_props_bytes), default=0)
    for route, page in astro_pages.items():
        if page.duplicate_island_styles:
            errors.append(f'{route}: repeated Emotion styles inside an island')
        family = 'landing' if route in LANDING_ROUTES else 'static' if route in STATIC_ROUTES else route.split('/')[1]
        if family not in FAMILIES:
            errors.append(f'{route}: unexpected route family')
            continue
        count, limit = FAMILIES[family]
        if count is None:
            reference_page = next_pages.get(route, IslandPage())
            count = reference_page.table_count
            if family == 'static':
                count = 1 if route == '/404/' else 0
            if family == 'reports' and route in ['/reports/all-bills-progress/', '/reports/mtfp-articles/']:
                count = 0
            if family == 'landing':
                count = count + 4 if route == '/' else 1 if route in ['/house/', '/senate/'] else count
            if family == 'calendar':
                count += 0 if route == '/calendar/' else (1 if any(heading.startswith('Calendar —') for heading in reference_page.headings) else 2)
        if len(page.island_props_bytes) != count or any(size > limit for size in page.island_props_bytes):
            errors.append(f'{route}: expected {count} islands with props below {limit} bytes each')
    for path in pilot.rglob('*.html'):
        html = path.read_text()
        if '__NEXT_DATA__' in html or '/_next/' in html:
            errors.append(f'{path.relative_to(pilot)}: expected no Next payloads')
    for directory in ['committee-bills', 'calendar-bills', 'page-bills', 'lookup-data', 'report-bills']:
        for path in (pilot / directory).glob('*.json'):
            try:
                payload = path.read_bytes()
                rows = json.loads(payload)
                if hashlib.sha256(payload).hexdigest() != path.stem:
                    errors.append(f'{path.relative_to(pilot)}: content hash mismatch')
                if directory == 'lookup-data':
                    valid = isinstance(rows, list) and all(isinstance(row, list) and len(row) in [3, 9] and isinstance(row[0], str) for row in rows)
                else:
                    valid = isinstance(rows, list) and all(isinstance(row, list) and len(row) >= 4 and row[0] == 2 for row in rows)
                if not valid:
                    errors.append(f'{path.relative_to(pilot)}: invalid bill rows')
            except (ValueError, TypeError) as error:
                errors.append(f'{path.relative_to(pilot)}: {error}')
    with tempfile.TemporaryDirectory(prefix='astro-parity-', dir=artifacts) as temporary:
        isolated = Path(temporary)
        (isolated / 'build').symlink_to(pilot.resolve(), target_is_directory=True)
        (isolated / '.documents').symlink_to(workspace / '.documents', target_is_directory=True)
        page_checks, _ = check_pages(isolated, base_path, release_document_index(workspace))
    def size(paths):
        return sum(path.stat().st_size for path in paths if path.is_file())
    family_bytes = {}
    for family in FAMILIES:
        html = size((reference / family).rglob('*.html'))
        data = size((reference / '_next/data').glob(f'*/{family}/*.json'))
        astro = size((pilot / family).rglob('*.html'))
        deferred = size((pilot / {'committees': 'committee-bills', 'calendar': 'calendar-bills', 'reports': 'report-bills'}.get(family, 'no-deferred-data')).glob('*.json'))
        if family == 'calendar':
            data += size((reference / '_next/data').glob('*/calendar.json'))
        if family == 'landing':
            html = size(reference / name / 'index.html' if name != 'index' else reference / 'index.html' for name in LANDING_ROUTES.values())
            astro = size(pilot / name / 'index.html' if name != 'index' else pilot / 'index.html' for name in LANDING_ROUTES.values())
            data = sum(size((reference / '_next/data').glob(f'*/{name}.json')) for name in LANDING_ROUTES.values())
            deferred = size((pilot / 'page-bills').glob('*.json')) + size((pilot / 'lookup-data').glob('*.json'))
        if family == 'static':
            html = size(reference / name for name in STATIC_ROUTES.values())
            astro = size(pilot / name for name in STATIC_ROUTES.values())
            data = sum(size((reference / '_next/data').glob(f'*/{name}.json')) for name in ['participation', '404'])
        family_bytes[family] = dict(nextHtml=html, nextData=data, astroHtml=astro, astroData=deferred, saved=html + data - astro - deferred)
    next_html, next_data, astro_html = (sum(item[field] for item in family_bytes.values()) for field in ['nextHtml', 'nextData', 'astroHtml'])
    return {
        'status': 'failed' if errors or page_checks['errors'] else 'succeeded',
        'releaseId': release_id, 'scope': 'full-site', 'deployed': False,
        'billPagesCompared': sum(route.startswith('/bills/') for route in actual),
        'lawmakerPagesCompared': sum(route.startswith('/lawmakers/') for route in actual), 'fallbackPages': len(expected.keys() - actual.keys()),
        'committeePagesCompared': sum(route.startswith('/committees/') for route in actual),
        'calendarPagesCompared': sum(route.startswith('/calendar/') for route in actual),
        'landingPagesCompared': sum(route in LANDING_ROUTES for route in actual),
        'reportPagesCompared': sum(route.startswith('/reports/') for route in actual),
        'cardPagesCompared': sum(route.startswith(('/bill-cards/', '/lawmaker-cards/')) for route in actual),
        'staticPagesCompared': sum(route in STATIC_ROUTES for route in actual),
        'standalone': True,
        'maxIslandPropsBytes': max_props_bytes,
        'familyRouteBytes': family_bytes,
        'errors': errors, 'pageChecks': page_checks,
        'routeBytes': {'nextHtml': next_html, 'nextData': next_data, 'astroHtml': astro_html,
                       'astroData': sum(item['astroData'] for item in family_bytes.values()),
                       'saved': sum(item['saved'] for item in family_bytes.values())},
        'sharedAssetBytes': {'nextStatic': size((reference / '_next/static').rglob('*')),
                             'astro': size((pilot / '_astro').rglob('*'))},
    }


def main():
    path = ROOT / '.artifacts/astro-parity-report.json'
    try:
        report = verify()
    except Exception as error:
        report = {'status': 'failed', 'error': str(error), 'deployed': False}
    path.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    if report['status'] != 'succeeded':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
