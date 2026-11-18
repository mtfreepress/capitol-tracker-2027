import json
import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.verify_astro import verify


class AstroParityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write('.artifacts/current.json', json.dumps({'releaseId': 'aaaaaaaaaaaaaaaa'}))
        self.write('.artifacts/releases/aaaaaaaaaaaaaaaa/data/documents/index.json', '{}')
        for name in ['build-report', 'astro-build-report']:
            self.write(f'.artifacts/{name}.json', json.dumps({'releaseId': 'aaaaaaaaaaaaaaaa', 'status': 'succeeded'}))
        self.write('config/session.json', json.dumps({'siteBasePath': '/local'}))
        self.write('build/index.html', '<main>Home</main>')
        self.write('build-astro/index.html', '<main>Home</main>' + '<astro-island></astro-island>' * 4)
        for name in ['all-bills', 'house', 'senate', 'governor']:
            self.write(f'build/{name}/index.html', f'<main>{name}</main>')
            self.write(f'build-astro/{name}/index.html', f'<main>{name}</main>' + ('<astro-island></astro-island>' if name in ['house', 'senate'] else ''))
        self.write('build/image.png', 'identical image bytes')
        self.write('build-astro/renamed.png', 'identical image bytes')
        self.html = '<title>HB 1</title><main><h1>HB 1</h1><p>Editorial note</p><img src="/local/image.png" alt="Newsletter"></main>'
        self.write('build/bills/hb-1/index.html', self.html)
        self.pilot_html = self.html.replace('image.png', 'renamed.png') + '<astro-island client="load"></astro-island>' * 2
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html)
        self.write('build/lawmakers/member/index.html', '<main><h1>Member</h1><p>Voting summary</p></main>')
        self.write('build-astro/lawmakers/member/index.html', '<main><h1>Member</h1><p>Voting summary</p></main><astro-island props="{}"></astro-island>')
        self.write('build/committees/group/index.html', '<main><h1>Group</h1><table><tr><td>Bill</td></tr></table></main>')
        self.write('build-astro/committees/group/index.html', '<main><h1>Group</h1><astro-island><table><tr><td>Bill</td></tr></table></astro-island></main>')
        self.write('build/calendar/index.html', '<body></body>')
        self.write('build-astro/calendar/index.html', '<body></body>')
        self.write('build/calendar/01-07-2025/index.html', '<main><h1>Jan 7</h1></main>')
        self.write('build-astro/calendar/01-07-2025/index.html', '<main><h1>Jan 7</h1></main>' + '<astro-island></astro-island>' * 2)
        for name in ['reports/all-bills-progress/index.html', 'participation/index.html', '404/index.html', '404.html', '_not-found/index.html', 'bill-cards/hb-1/index.html', 'lawmaker-cards/member/index.html']:
            self.write(f'build/{name}', '<body><p>Content</p></body>')
            islands = 1 if name.startswith(('404/index', 'bill-cards/')) else 0
            self.write(f'build-astro/{name}', '<body><p>Content</p></body>' + '<astro-island></astro-island>' * islands)
        (self.root / '.documents').mkdir()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def test_compares_renamed_images_and_preserves_reference_build(self):
        result = verify(self.root)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['billPagesCompared'], 1)
        self.assertEqual(result['fallbackPages'], 0)
        self.assertEqual((self.root / 'build/bills/hb-1/index.html').read_text(), self.html)

    def test_lost_editorial_content_fails(self):
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html.replace('<p>Editorial note</p>', ''))
        self.assertIn('/bills/hb-1/: mainText changed', verify(self.root)['errors'])

    def test_broken_pilot_navigation_fails(self):
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html + '<a href="/local/missing/">Missing</a>')
        self.assertEqual(verify(self.root)['pageChecks']['errors'][0]['reason'], 'missing target')

    def test_changed_image_fails(self):
        self.write('build-astro/renamed.png', 'different bytes')
        self.assertIn('/bills/hb-1/: images changed', verify(self.root)['errors'])

    def test_failed_or_stale_build_cannot_pass(self):
        self.write('.artifacts/astro-build-report.json', json.dumps({'status': 'succeeded', 'releaseId': 'old'}))
        with self.assertRaisesRegex(ValueError, 'current release'):
            verify(self.root)

    def test_unexpected_hydration_or_route_loss_fails(self):
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html + '<script id="__NEXT_DATA__">{}</script>')
        self.assertEqual(verify(self.root)['status'], 'failed')
        (self.root / 'build-astro/bills/hb-1/index.html').unlink()
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_large_island_payloads_fail(self):
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html.replace('client="load"', f'props="{"x" * 16385}"'))
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_lawmaker_route_loss_and_statistics_changes_fail(self):
        path = self.root / 'build-astro/lawmakers/member/index.html'
        path.write_text(path.read_text().replace('Voting summary', 'Incorrect statistics'))
        self.assertIn('/lawmakers/member/: mainText changed', verify(self.root)['errors'])
        path.unlink()
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_lawmaker_hydration_budget_is_enforced(self):
        self.write('build-astro/lawmakers/member/index.html', '<main><h1>Member</h1><p>Voting summary</p></main>' + '<astro-island></astro-island>' * 2)
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_committee_islands_must_match_reference_tables(self):
        path = self.root / 'build-astro/committees/group/index.html'
        path.write_text(path.read_text().replace('<astro-island>', '').replace('</astro-island>', ''))
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_missing_deferred_committee_data_fails(self):
        path = self.root / 'build-astro/committees/group/index.html'
        path.write_text(path.read_text().replace('<table>', '<div data-bills-url="/local/committee-bills/missing.json"></div><table>'))
        self.assertEqual(verify(self.root)['pageChecks']['errors'][0]['reason'], 'missing target')

    def test_corrupt_deferred_committee_payload_fails(self):
        self.write('build-astro/committee-bills/incorrect-hash.json', '[]')
        self.assertIn('committee-bills/incorrect-hash.json: content hash mismatch', verify(self.root)['errors'])

    def test_calendar_missing_navigation_or_route_fails(self):
        path = self.root / 'build-astro/calendar/01-07-2025/index.html'
        path.write_text('<main><h1>Jan 7</h1></main><astro-island></astro-island>')
        self.assertEqual(verify(self.root)['status'], 'failed')
        path.unlink()
        self.assertEqual(verify(self.root)['status'], 'failed')

    def test_calendar_counts_root_data_and_rejects_corrupt_table_data(self):
        self.write('build/_next/data/release/calendar.json', '{}')
        self.assertEqual(verify(self.root)['familyRouteBytes']['calendar']['nextData'], 2)
        self.write('build-astro/calendar-bills/incorrect-hash.json', '[]')
        self.assertIn('calendar-bills/incorrect-hash.json: content hash mismatch', verify(self.root)['errors'])

    def test_repeated_emotion_styles_inside_an_island_fail(self):
        repeated = '<style data-emotion="css row">.css-row{color:red}</style>' * 2
        self.write('build-astro/bills/hb-1/index.html', self.pilot_html.replace('client="load">', 'client="load">' + repeated))
        self.assertIn('/bills/hb-1/: repeated Emotion styles inside an island', verify(self.root)['errors'])

    def test_landing_root_content_and_islands_are_checked(self):
        self.write('build-astro/index.html', '<main>Incorrect homepage</main>')
        errors = verify(self.root)['errors']
        self.assertIn('/: mainText changed', errors)
        self.assertTrue(any('expected 4 islands' in error for error in errors))

    def test_missing_lookup_file_fails(self):
        path = self.root / 'build-astro/index.html'
        path.write_text(path.read_text() + '<div data-lookup-url="/local/lookup-data/missing.json"></div>')
        self.assertEqual(verify(self.root)['pageChecks']['errors'][0]['reason'], 'missing target')

    def test_card_content_outside_main_cannot_silently_change(self):
        self.write('build-astro/bill-cards/hb-1/index.html', '<body>Missing bill title<astro-island></astro-island></body>')
        self.assertIn('/bill-cards/hb-1/: mainText changed', verify(self.root)['errors'])

    def test_any_unmigrated_route_or_missing_standalone_asset_fails(self):
        self.write('build/forgotten/index.html', '<main>Forgotten route</main>')
        self.assertEqual(verify(self.root)['status'], 'failed')
        self.write('build-astro/index.html', '<main>Home</main><script src="/local/reference-only.js"></script>' + '<astro-island></astro-island>' * 4)
        self.write('build/reference-only.js', 'reference asset')
        self.assertTrue(verify(self.root)['pageChecks']['errors'])
