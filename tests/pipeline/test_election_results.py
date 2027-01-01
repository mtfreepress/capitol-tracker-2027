import csv
import json
import tempfile
import unittest
from pathlib import Path

from packages.data.election_results import build_districts, read_canvass, review_roster
from packages.interface.session import load_session_config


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

    def build(self, **overrides):
        files = load_session_config().input_files
        inputs = dict(raw=files["electionCanvass"], geographies=files["districtGeographies"],
                      precincts=files["electionResults"], holdover_general=files["holdoverResults"],
                      primary=files["primaryResults"], governor_districts=files["governorDistricts"],
                      holdover_primary=files["holdoverPrimary"])
        return build_districts(**{**inputs, **overrides})

    def test_last_general_election_for_all_districts(self):
        districts, report = self.build()
        self.assertEqual(len(districts), 150)
        self.assertEqual(districts, json.loads(load_session_config().input_files["districts"].read_text()))
        for chamber, year, races, votes in [
            ("HD", "2026", 100, 468057), ("SD", "2026", 25, 228869), ("SD", "2024", 25, 288979)
        ]:
            selected = [d for d in districts if d["key"].startswith(chamber) and d["last_election"] == year]
            self.assertEqual(len(selected), races)
            self.assertEqual(sum(c["votes"] for d in selected for c in d["gen_elex"]["leg"]), votes)
            for d in selected:
                self.assertEqual(d["results_year"], year)
                self.assertTrue(d["pri_elex"]["leg"])
                for party in {c["party"] for c in d["pri_elex"]["leg"]}:
                    self.assertAlmostEqual(sum(c["percent"] for c in d["pri_elex"]["leg"] if c["party"] == party), 1)
                self.assertAlmostEqual(sum(c["percent"] for c in d["gen_elex"]["leg"]), 1)
        self.assertEqual(report["districtsWithGeneralResults"], 150)
        self.assertEqual(len(report["sources"]), 7)
        archived = json.loads(load_session_config().input_files["governorDistricts"].read_text())
        self.assertEqual({d["key"]: d["gen_elex"]["gov"] for d in districts},
                         {d["key"]: d["gen_elex"]["gov"] for d in archived})
        primary = [c for d in districts if d["last_election"] == "2026" for c in d["pri_elex"]["leg"]]
        self.assertEqual(len(primary), 301)
        self.assertEqual(sum(c["votes"] for c in primary), 378130)

    def test_missing_primary_or_governor_results_block_output(self):
        files = load_session_config().input_files
        lines = files["primaryResults"].read_text().splitlines()
        self.raw.write_text("\n".join(line for line in lines if not line.startswith("SD-1,")))
        with self.assertRaisesRegex(ValueError, "primary coverage"):
            self.build(primary=self.raw)
        self.raw.write_text("404: Not Found")
        with self.assertRaisesRegex(ValueError, "missing election columns"):
            self.build(primary=self.raw)
        self.raw.write_text("[]")
        with self.assertRaisesRegex(ValueError, "governor results"):
            self.build(governor_districts=self.raw)

    def test_missing_holdover_or_conflicting_precinct_totals_block_output(self):
        files = load_session_config().input_files
        lines = files["holdoverResults"].read_text().splitlines()
        self.raw.write_text("\n".join(line for line in lines if not line.startswith("SD-2,")))
        with self.assertRaisesRegex(ValueError, "holdover districts"):
            self.build(holdover_general=self.raw)
        self.write([self.row()])
        with self.assertRaisesRegex(ValueError, "differ from the final canvass"):
            self.build(raw=self.raw)

    def test_roster_review_requires_results_and_flags_different_winners(self):
        roster = [{"district": "HD 31", "name": "Natalie Weeks O'Neal", "party": "D"}]
        with self.assertRaisesRegex(ValueError, "missing election results"):
            review_roster(roster, [])
        districts, _ = self.build()
        self.assertEqual(review_roster(roster, districts), {"membersWithResults": 1, "winnerDifferences": []})
        roster[0]["name"] = "Someone Else"
        self.assertEqual(len(review_roster(roster, districts)["winnerDifferences"]), 1)
