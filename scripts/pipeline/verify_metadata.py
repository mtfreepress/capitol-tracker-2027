"""Check crawler, canonical/social and analytics output before publication."""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.pipeline.crawlers import indexable
from scripts.pipeline.verify_pages import Page, route_for

ORIGIN = 'https://projects.montanafreepress.org'


class MetadataPage(Page):
    def __init__(self):
        super().__init__()
        self.meta = defaultdict(list)
        self.canonicals = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        values = dict(attrs)
        if tag == 'meta':
            key = values.get('property') or values.get('name')
            if key: self.meta[key.lower()].append(values.get('content', ''))
        if tag == 'script' and values.get('src'): self.scripts.append(values['src'])
        if tag == 'link' and 'canonical' in values.get('rel', '').split():
            self.canonicals.append(values.get('href'))


def check_metadata(output: Path, base_path: str, *, production: bool, feature_image: str, allow_indexing: bool = False):
    indexing = production and allow_indexing is True
    errors, expected_urls, tracking_ids = [], set(), set()
    pages = list(sorted(output.rglob('*.html')))
    content_count = noindex_count = 0
    image_url = ORIGIN + base_path + '/' + feature_image
    image_path = (output / feature_image).resolve()
    image_dimensions = None
    if not image_path.is_relative_to(output.resolve()) or not image_path.is_file():
        errors.append({'path': feature_image, 'reason': 'missing or unsafe social image'})
    else:
        with image_path.open('rb') as source: header = source.read(24)
        if header.startswith(b'\x89PNG\r\n\x1a\n') and len(header) == 24:
            image_dimensions = struct.unpack('>II', header[16:24])
    for path in pages:
        relative = path.relative_to(output)
        page = MetadataPage(); html = path.read_text(); page.feed(html)
        def fail(reason): errors.append({'path': relative.as_posix(), 'reason': reason})
        eligible = indexable(relative)
        should_index = indexing and eligible
        directives = {part.strip().lower() for value in page.meta.get('robots', []) for part in value.split(',')}
        if should_index:
            if directives & {'noindex', 'nofollow', 'none'}: fail('production content blocks indexing')
        elif 'noindex' not in directives:
            fail('page lacks required noindex')
        if 'noindex' in directives: noindex_count += 1
        ga = [url for url in page.scripts if urlsplit(url).hostname == 'www.googletagmanager.com']
        parsely = [url for url in page.scripts if urlsplit(url).hostname == 'cdn.parsely.com']
        if not production and (ga or parsely): fail('staging includes analytics')
        if not eligible: continue
        content_count += 1
        canonical = ORIGIN + base_path + route_for(path, output)
        if page.canonicals != [canonical]: fail('canonical does not match the rendered route')
        for field, expected in [('og:url', canonical), ('image', image_url), ('og:image', image_url), ('twitter:image', image_url)]:
            if page.meta.get(field) != [expected]: fail(f'incorrect {field}')
        if image_dimensions:
            for field, expected in zip(['og:image:width', 'og:image:height'], image_dimensions):
                if page.meta.get(field) != [str(expected)]: fail(f'incorrect {field}')
        if not ''.join(page.title).strip(): fail('missing page title')
        if len(page.structured_data) != 1:
            fail('expected one structured-data record')
        else:
            try:
                metadata = json.loads(page.structured_data[0])
                if not isinstance(metadata, dict) or metadata.get('url') != canonical or metadata.get('image') != image_url:
                    fail('structured data does not match canonical/social URLs')
            except (ValueError, TypeError): fail('invalid structured data')
        if should_index:
            expected_urls.add(canonical)
        if production:
            if len(ga) != 1 or len(parsely) != 1: fail('production content missing or duplicating analytics')
            for url in ga:
                identifier = parse_qs(urlsplit(url).query).get('id', [''])[0]
                tracking_ids.add(identifier)
                pattern = r"gtag\s*\(\s*['\"]config['\"]\s*,\s*['\"]" + re.escape(identifier) + r"['\"]"
                if not identifier or not re.search(pattern, html): fail('analytics tag lacks matching configuration')
    sitemap = output / 'sitemap.xml'
    if indexing:
        try:
            tree = ET.fromstring(sitemap.read_text())
            urls = [node.text for node in tree.findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
            if set(urls) != expected_urls or len(urls) != len(set(urls)):
                errors.append({'path': 'sitemap.xml', 'reason': 'sitemap does not match indexable content pages'})
        except (OSError, ET.ParseError): errors.append({'path': 'sitemap.xml', 'reason': 'missing or invalid sitemap'})
    elif list(output.glob('sitemap*')):
        errors.append({'path': 'sitemap*', 'reason': 'sitemap present with indexing disabled'})
    robots = output / 'robots.txt'
    text = robots.read_text() if robots.is_file() else ''
    expected_robots = f'User-agent: *\nAllow: /\nSitemap: {ORIGIN}{base_path}/sitemap.xml\n' if indexing else 'User-agent: *\nDisallow: /\n'
    if text != expected_robots: errors.append({'path': 'robots.txt', 'reason': 'incorrect environment crawler rules'})
    return {'status': 'failed' if errors else 'succeeded', 'environment': 'production' if production else 'staging',
            'basePath': base_path, 'pages': len(pages), 'contentPages': content_count, 'noindexPages': noindex_count,
            'indexing': indexing, 'sitemapUrls': len(expected_urls), 'analyticsIds': sorted(tracking_ids),
            'socialImage': image_url, 'socialImageDimensions': image_dimensions, 'errors': errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--environment', choices=['staging', 'production'], required=True)
    parser.add_argument('--base-path', required=True)
    args = parser.parse_args()
    session = json.loads((args.workspace / 'config/session.json').read_text())
    result = check_metadata(args.workspace / 'build-astro', args.base_path,
                            production=args.environment == 'production', feature_image=session['featureImage'],
                            allow_indexing=session.get('allowSearchIndexing') is True)
    target = args.workspace / '.artifacts/metadata-report.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result['errors']))


if __name__ == '__main__': main()
