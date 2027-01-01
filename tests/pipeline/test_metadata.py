import json
import struct
import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.crawlers import prepare
from scripts.pipeline.verify_metadata import check_metadata

ORIGIN = 'https://projects.montanafreepress.org'


class MetadataTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.prefix = '/capitol-test'
        self.image = ORIGIN + self.prefix + '/feature.png'
        (self.root / 'feature.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'\0'*8 + struct.pack('>II', 593, 250))
        for name in ['', 'bills/hb-1']:
            canonical = ORIGIN + self.prefix + '/' + (name + '/' if name else '')
            metadata = json.dumps({'url': canonical, 'image': self.image})
            html = f'''<html><head><title>Tracker</title><meta name="robots" content="noindex,nofollow">
              <link rel="canonical" href="{canonical}"><meta property="og:url" content="{canonical}">
              <meta name="image" content="{self.image}"><meta property="og:image" content="{self.image}">
              <meta name="twitter:image" content="{self.image}"><meta property="og:image:width" content="593">
              <meta property="og:image:height" content="250"><script type="application/ld+json">{metadata}</script>
              </head><body>Page</body></html>'''
            self.write((name + '/' if name else '') + 'index.html', html)
        for name in ['bill-cards/hb-1/index.html', 'lawmaker-cards/person/index.html', 'calendar/index.html', '404/index.html', '_not-found/index.html', '404.html']:
            self.write(name, '<html><head></head><body>Helper page</body></html>')

    def write(self, name, html):
        path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(html)

    def production(self):
        for name in ['index.html', 'bills/hb-1/index.html']:
            path = self.root / name
            path.write_text(path.read_text().replace('</head>', '''<script src="https://www.googletagmanager.com/gtag/js?id=G-TEST"></script>
              <script>gtag('config','G-TEST');</script><script src="https://cdn.parsely.com/keys/montanafreepress.org/p.js"></script></head>'''))
        prepare(self.root, self.prefix, production=True, allow_indexing=True)

    def check(self, production, allow_indexing=True):
        return check_metadata(self.root, self.prefix, production=production, feature_image='feature.png',
                              allow_indexing=allow_indexing)

    def test_production_indexes_content_and_excludes_cards_redirects_and_errors(self):
        self.production()
        result = self.check(True)
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['contentPages'], 2)
        self.assertEqual(result['sitemapUrls'], 2)
        self.assertEqual(result['noindexPages'], 6)
        self.assertEqual(result['analyticsIds'], ['G-TEST'])
        sitemap = (self.root / 'sitemap.xml').read_text()
        for name in ['bill-cards', 'lawmaker-cards', 'calendar', '404', '_not-found']: self.assertNotIn(name, sitemap)
        before = (self.root / 'sitemap.xml').read_bytes()
        prepare(self.root, self.prefix, production=True, allow_indexing=True)
        self.assertEqual(before, (self.root / 'sitemap.xml').read_bytes())

    def test_production_prelaunch_retains_analytics_and_requires_noindex_on_all_pages(self):
        self.production()
        result = prepare(self.root, self.prefix, production=True)
        self.assertFalse(result['indexing'])
        checks = self.check(True, allow_indexing=False)
        self.assertEqual(checks['errors'], [])
        self.assertEqual(checks['noindexPages'], checks['pages'])
        self.assertEqual(checks['analyticsIds'], ['G-TEST'])
        self.assertFalse(list(self.root.glob('sitemap*')))
        path = self.root / 'index.html'
        path.write_text(path.read_text().replace('noindex', 'index'))
        self.write('sitemap.xml', 'unexpected')
        reasons = {e['reason'] for e in self.check(True, allow_indexing=False)['errors']}
        self.assertIn('page lacks required noindex', reasons)
        self.assertIn('sitemap present with indexing disabled', reasons)
        prepare(self.root, self.prefix, production=True, allow_indexing=True)
        self.assertEqual(self.check(True)['errors'], [])

    def test_staging_retains_noindex_everywhere_and_has_no_analytics(self):
        prepare(self.root, self.prefix)
        self.assertEqual(self.check(False)['errors'], [])
        path = self.root / 'index.html'
        path.write_text(path.read_text() + '<script src="https://www.googletagmanager.com/gtag/js?id=G-TEST"></script>')
        self.assertIn('staging includes analytics', [e['reason'] for e in self.check(False)['errors']])

    def test_wrong_social_dimensions_canonical_and_structured_urls_fail(self):
        self.production()
        path = self.root / 'index.html'
        path.write_text(path.read_text().replace('content="593"', 'content="1920"').replace(self.prefix + '/', '/old-tracker/'))
        reasons = {e['reason'] for e in self.check(True)['errors']}
        self.assertIn('incorrect og:image:width', reasons)
        self.assertIn('canonical does not match the rendered route', reasons)
        self.assertIn('structured data does not match canonical/social URLs', reasons)

    def test_unindexable_content_and_invalid_sitemap_fail(self):
        self.production()
        path = self.root / 'index.html'
        path.write_text(path.read_text().replace('<head>', '<head><meta name="robots" content="noindex">'))
        (self.root / 'sitemap.xml').write_text('<broken>')
        reasons = {e['reason'] for e in self.check(True)['errors']}
        self.assertIn('production content blocks indexing', reasons)
        self.assertIn('missing or invalid sitemap', reasons)

    def test_analytics_must_have_matching_configuration(self):
        self.production()
        path = self.root / 'index.html'; path.write_text(path.read_text().replace("gtag('config','G-TEST');", ''))
        self.assertIn('analytics tag lacks matching configuration', [e['reason'] for e in self.check(True)['errors']])
