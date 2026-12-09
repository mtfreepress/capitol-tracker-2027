import csv
import tempfile
import unittest
from pathlib import Path

from packages.data.election_results import build_districts, read_canvass


class ElectionCanvassTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.raw = self.root / '2026-general.csv'
        self.fields = ['County ID', 'County', 'Precinct', 'Race', 'District', 'Party', 'Votes', 'Full Name On Ballot']

    def write(self, rows):
        with self.raw.open('w', newline='', encoding='utf-8-sig') as source:
            writer = csv.DictWriter(source, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(rows)

    def row(self, **changes):
        row = dict(zip(self.fields, ['1', 'FIRST', '01', 'STATE REPRESENTATIVE DISTRICT 1', 'HD 001', 'REP', '60', 'FIRST CANDIDATE']))
        return {**row, **changes}

    def test_county_precinct_totals_and_same_surname_candidates_stay_distinct(self):
        self.write([self.row(), self.row(**{'County ID': '2', 'County': 'SECOND', 'Votes': '40'}),
                    self.row(**{'Party': 'DEM', 'Full Name On Ballot': 'OTHER CANDIDATE', 'Votes': '20'}),
                    self.row(**{'Race': 'UNITED STATES SENATOR', 'District': 'Montana', 'Votes': '999'})])
        totals, report = read_canvass(self.raw)
        self.assertEqual(totals['HD 1'][('FIRST CANDIDATE', 'R')], 100)
        self.assertEqual(totals['HD 1'][('OTHER CANDIDATE', 'D')], 20)
        self.assertEqual(report, {'rawRows': 4, 'legislativeRows': 3})

    def test_invalid_or_duplicate_precinct_records_fail(self):
        cases = [([self.row(), self.row()], 'duplicate'),
                 ([self.row(Votes='-1')], 'vote count'),
                 ([self.row(District='SD 01')], 'mismatch'),
                 ([self.row(Party='UNKNOWN')], 'unsupported party'),
                 ([self.row(**{'Full Name On Ballot': ''})], 'missing candidate')]
        for rows, error in cases:
            with self.subTest(error=error):
                self.write(rows)
                with self.assertRaisesRegex(ValueError, error):
                    read_canvass(self.raw)

    def test_real_canvass_conserves_votes_and_keeps_other_years_out(self):
        root = Path(__file__).resolve().parents[2]
        raw = root / 'inputs/raw-results/2026-general.csv'
        geography = root / 'inputs/districts/2024-to-2033-district-geographies.csv'
        districts, report = build_districts(raw, geography)
        self.assertEqual((report['houseRaces'], report['senateRaces']), (100, 25))
        self.assertEqual(len(districts), 150)
        self.assertEqual(sum(c['votes'] for d in districts if d['key'].startswith('HD') for c in d['gen_elex']['leg']), 468057)
        self.assertEqual(sum(c['votes'] for d in districts if d['key'].startswith('SD') for c in d['gen_elex']['leg']), 228869)
        for district in districts:
            candidates = district['gen_elex']['leg']
            self.assertEqual(district['pri_elex'], {'leg': []})
            self.assertEqual(set(district['gen_elex']), {'leg'})
            if candidates:
                self.assertEqual(district['last_election'], '2026')
                self.assertAlmostEqual(sum(c['percent'] for c in candidates), 1)
            else:
                self.assertTrue(district['key'].startswith('SD'))
                self.assertEqual(district['last_election'], '2024')
        self.assertEqual(len(report['districtsWithoutSelectedYearResults']), 25)
        self.assertFalse(report['historicalResultsIncluded'])
        self.assertEqual({Path(p).name for p in report['sources']}, {'2026-general.csv', geography.name})
        self.assertEqual(districts, build_districts(raw, geography)[0])

    def test_missing_or_unexpected_race_blocks_output(self):
        root = Path(__file__).resolve().parents[2]
        for row in [self.row(), self.row(Race='STATE SENATOR DISTRICT 2', District='SD 02')]:
            with self.subTest(district=row['District']):
                self.write([row])
                with self.assertRaisesRegex(ValueError, 'coverage mismatch'):
                    build_districts(self.raw, root / 'inputs/districts/2024-to-2033-district-geographies.csv')
