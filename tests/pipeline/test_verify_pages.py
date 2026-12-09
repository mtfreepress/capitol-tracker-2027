import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.verify_pages import check_pages, snapshot, compare_snapshot


class PageCheckTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.write('build/index.html', '<title>Home</title><main><h1>Home</h1></main>')
        self.write('build/bills/hb-1/index.html', '<main><h1 id="votes">HB 1</h1></main>')
        self.write('build/image.png', 'image')
        self.write('.documents/bill-texts/HB-1/Bill text.pdf', '%PDF-1.7')

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def check(self, html, prefix='/local'):
        self.write('build/index.html', html)
        return check_pages(self.root, prefix)[0]

    def test_local_routes_fragments_assets_and_encoded_pdf_paths(self):
        report = self.check('''<a href="/local/bills/hb-1?x=1#votes">Bill</a>
            <a href="/local/bill-texts/HB-1/Bill%20text.pdf">PDF</a>
            <img srcset="/local/image.png 1x, /local/image.png 2x" src="/local/image.png"/>
            <a href="https://external.example/missing">External</a>
            <a href="mailto:editor@example.com">Mail</a>''')
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['checkedUrls'], 3)

    def test_missing_target_and_fragment_fail(self):
        report = self.check('<a href="/local/no-page/">Missing</a><a href="/local/bills/hb-1/#missing">Anchor</a>')
        self.assertEqual({error['reason'] for error in report['errors']}, {'missing target', 'missing fragment'})

    def test_root_relative_link_must_respect_prefix(self):
        report = self.check('<img src="/image.png"><a href="https://projects.montanafreepress.org/historic/">Archive</a>')
        self.assertEqual(len(report['errors']), 1)
        self.assertEqual(report['errors'][0]['reason'], 'link escapes configured base path')

    def test_canonical_metadata_targets_are_checked(self):
        report = self.check('<link rel="canonical" href="https://projects.montanafreepress.org/local/hb-1/"><meta property="og:image" content="/local/missing.png">')
        self.assertEqual(sum(error['reason'] == 'missing target' for error in report['errors']), 2)

    def test_canonical_must_identify_this_page_even_when_target_exists(self):
        report = self.check('<link rel="canonical" href="https://projects.montanafreepress.org/local/bills/hb-1/">')
        self.assertEqual(report['errors'][0]['reason'], 'canonical URL does not match rendered route')

    def test_root_hosting_and_relative_links(self):
        report = self.check('<a href="bills/hb-1/#votes">Bill</a><img src="image.png">', prefix='')
        self.assertEqual(report['errors'], [])

    def test_document_index_covers_documents_not_linked_in_html(self):
        self.write('build/document-index.json', json.dumps({'bill-texts': {'HB-2': [{'url': '/local/bill-texts/HB-2/missing.pdf'}]}}))
        report = self.check('<main>Home</main>')
        self.assertEqual(report['errors'][0]['sources'], ['document-index.json'])

    def test_jsonld_must_be_valid(self):
        report = self.check('<script type="application/ld+json">{"headline": "bad "quote""}</script>')
        self.assertEqual(report['errors'][0]['reason'], 'invalid JSON-LD')

    def test_canonical_document_index_is_checked_when_excluded_from_export(self):
        self.write('.artifacts/current.json', json.dumps({'releaseId': 'aaaaaaaaaaaaaaaa'}))
        self.write('.artifacts/releases/aaaaaaaaaaaaaaaa/data/documents/index.json', json.dumps({
            'amendments': {'HB-1': [{'url': '/local/amendments/HB-1/missing.pdf'}]},
        }))
        report = self.check('<main>Home</main>')
        self.assertEqual(report['errors'][0]['reason'], 'missing target')
        self.assertEqual(report['errors'][0]['sources'], ['document-index.json'])

    def test_missing_canonical_document_index_fails(self):
        self.write('.artifacts/current.json', json.dumps({'releaseId': 'aaaaaaaaaaaaaaaa'}))
        with self.assertRaisesRegex(ValueError, 'missing its document index'):
            self.check('<main>Home</main>')

    def test_empty_build_is_not_success(self):
        (self.root / 'build/index.html').unlink()
        self.assertTrue(check_pages(self.root, '/local')[0]['errors'])

    def test_snapshot_ignores_renderer_markup_but_catches_content_and_route_changes(self):
        self.write('build/index.html', '<title>Home</title><main><h1>Home</h1><p>Hello <b>world</b></p></main>')
        _, pages = check_pages(self.root, '/local')
        expected = snapshot(pages, '/local', 'release', routes=['/'])
        self.write('build/index.html', '<title>Home</title><main class="new-renderer"><h1>Home</h1><p>Hello <span>world</span></p></main>')
        _, pages = check_pages(self.root, '/local')
        actual = snapshot(pages, '/local', 'release', routes=['/'])
        self.assertEqual(compare_snapshot(actual, expected), [])
        changed = copy.deepcopy(actual)
        changed['pages']['/']['mainText'] = 'Wrong content'
        changed['routes'].remove('/bills/hb-1/')
        self.assertEqual(len(compare_snapshot(changed, expected)), 2)
        changed['releaseId'] = 'different-data'
        self.assertIn('Snapshot release differs', compare_snapshot(changed, expected)[0])

    def test_snapshots_normalize_local_prefixes(self):
        snapshots = []
        for prefix in ('/local', ''):
            self.write('build/index.html', f'<main><a href="{prefix}/bills/hb-1/">Bill</a><img src="{prefix}/image.png" alt="Image"></main>')
            _, pages = check_pages(self.root, prefix)
            snapshots.append(snapshot(pages, prefix, 'release', routes=['/']))
        self.assertEqual(compare_snapshot(*snapshots), [])


if __name__ == '__main__':
    unittest.main()
