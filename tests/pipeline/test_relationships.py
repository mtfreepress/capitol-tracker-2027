import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages.data.relationships import Repository, build_repository, source_json, bill_records, close_active, source_csv
from packages.data.generated_actions import build_generated_actions


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


class RelationshipTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(close_active)
        self.root = Path(self.temporary.name)
        self.state = self.root / 'state'
        self.session = self.state / 'sessions/3'
        self.model = self.root / 'relationships/model.sqlite'
        self.status = {'id': 100, 'timeStamp': '2027-01-05T09:00:00', 'vote': {'id': 200},
                       'billStatusCode': {'id': 5, 'name': '(H) 2nd Reading Passed', 'chamber': 'HOUSE'}}
        self.bill = {'id': 10, 'sessionId': 3, 'billNumber': 10, 'billType': {'id': 1, 'code': 'HB'},
                     'sponsorId': 7, 'draft': {'id': 11, 'billStatuses': [self.status]}}
        self.vote = {'id': 200, 'sessionId': 3, 'bill': {'id': 10, 'billNumber': 10},
                     'billStatus': self.status, 'motion': 'Do Pass',
                     'legislatorVotes': [{'id': 300, 'legislatorId': 7, 'voteType': 'YES'}]}
        self.person = {'id': 7, 'name': 'Jane Doe', 'firstName': 'Jane', 'lastName': 'Doe', 'party': 'D'}
        write(self.session / 'bills/records/HB-10.json', self.bill)
        write(self.session / 'bills/raw.json', {'content': [self.bill, {'id': 12, 'sessionId': 3, 'billNumber': None, 'draft': {'id': 13}}]})
        write(self.session / 'votes/HB-10.json', [self.vote])
        write(self.session / 'executive-actions/HB-10.json', [])
        write(self.session / 'hearings/HB-10.json', [])
        write(self.state / 'legislators/lookup.json', {'7': self.person})
        self.roster = self.root / 'roster.json'
        write(self.roster, [{'sourceId': 7, 'name': 'Jane Doe', 'first_name': 'Jane', 'last_name': 'Doe', 'committees': [{'committee': 'house-judiciary', 'role': 'chair'}]}])
        self.committees = self.root / 'committees.csv'
        self.committees.write_text('sourceId,committeeKey,displayName\n20,house-judiciary,House Judiciary\n')
        write(self.session / 'session-inputs/standing.json', [{'id': 20, 'sessionId': 3, 'memberships': [{'id': 21, 'legislatorId': 7, 'type': {'id': 1, 'name': 'Chair'}}]}])
        write(self.session / 'documents/metadata/bill-texts/HB-10.json', [{'id': 400, 'fileName': 'HB0010.pdf', 'date': '2027-01-01'}])

    def build(self):
        return build_repository(self.state, 3, self.model, roster_path=self.roster, committees_path=self.committees)

    def test_source_views_round_trip_without_losing_partial_records_or_order(self):
        report = self.build()
        self.assertEqual(report['entities']['bills'], 2)
        self.assertEqual(report['entities']['votes'], 1)
        self.assertEqual(report['entities']['floorBallots'], 1)
        self.assertEqual(report['unresolvedSourceIdentities'], [])
        repo = Repository(self.model)
        self.addCleanup(repo.close)
        for path in [*self.state.rglob('*.json'), self.roster]:
            with self.subTest(path=path): self.assertEqual(repo.read(path), json.loads(path.read_text()))
        self.assertEqual(repo.read(self.committees)[0]['sourceId'], '20')
        views = repo.db.execute("SELECT count(*) FROM entity_views v JOIN entities e ON v.entity_id=e.id WHERE e.kind='votes'").fetchone()[0]
        self.assertEqual(views, 2)  # status summary and full roll call, under one source identity
        self.assertFalse(repo.db.execute('PRAGMA foreign_key_check').fetchall())
        self.assertIn(('/legislatorVotes/0', '3/floorBallots/300'), repo.related('3/votes/200', 'legislatorVotes'))
        self.assertEqual(repo.related('3/floorBallots/300', 'legislatorId'), [('legislatorId', '3/legislators/7')])

    def test_generators_use_model_after_raw_records_and_votes_are_removed(self):
        self.build()
        expected = self.root / 'expected'
        build_generated_actions(state=self.state, session_id=3, output=expected)
        for p in [self.session / 'bills/records/HB-10.json', self.session / 'votes/HB-10.json', self.state / 'legislators/lookup.json']:
            p.unlink()
        actual = self.root / 'actual'
        with patch.dict(os.environ, {'CAPITOL_RELATIONSHIPS': str(self.model)}):
            build_generated_actions(state=self.state, session_id=3, output=actual)
            self.assertEqual(source_json(self.roster)[0]['committees'][0]['role'], 'chair')
        self.assertEqual((actual / 'HB-10-actions.json').read_bytes(), (expected / 'HB-10-actions.json').read_bytes())

    def test_scope_mismatch_and_missing_view_fail_closed(self):
        self.build()
        with patch.dict(os.environ, {'CAPITOL_RELATIONSHIPS': str(self.model)}):
            with self.assertRaisesRegex(ValueError, 'wrong session'):
                list(bill_records(self.state, 2))
            p = self.session / 'votes/HB-99.json'
            write(p, [])
            with self.assertRaisesRegex(ValueError, 'Missing relationship source view'):
                source_json(p)

    def test_historical_insertion_keeps_official_identities(self):
        self.build()
        repo = Repository(self.model)
        old = set(repo.db.execute('SELECT identity FROM identities'))
        repo.close()
        self.bill['draft']['billStatuses'].insert(0, {'id': 99, 'timeStamp': '2027-01-04', 'billStatusCode': {'id': 4, 'name': 'Introduced'}})
        write(self.session / 'bills/records/HB-10.json', self.bill)
        self.build()
        repo = Repository(self.model); self.addCleanup(repo.close)
        self.assertTrue(old <= set(repo.db.execute('SELECT identity FROM identities')))
        self.assertIn(('3/statuses/100',), old)

    def test_failed_rebuild_preserves_previous_model(self):
        self.build()
        previous = self.model.read_bytes()
        self.bill['sessionId'] = 2
        write(self.session / 'bills/records/HB-10.json', self.bill)
        with self.assertRaisesRegex(ValueError, 'wrong source session'): self.build()
        self.assertEqual(self.model.read_bytes(), previous)

    def test_tampered_payload_and_dangling_relationship_are_detected(self):
        self.build()
        db = sqlite3.connect(self.model)
        db.execute("UPDATE entity_views SET payload='{}' WHERE entity_id=(SELECT id FROM entities WHERE kind='votes')")
        db.commit(); db.close()
        repo = Repository(self.model); self.addCleanup(repo.close)
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            repo.read(self.session / 'votes/HB-10.json')
        db = sqlite3.connect(self.model); db.execute('PRAGMA foreign_keys=ON')
        with self.assertRaises(sqlite3.IntegrityError): db.execute('INSERT INTO links VALUES(999999,?,999999)', ('bad',))
        db.close()

    def test_tampered_root_is_detected_and_native_queries_are_session_scoped(self):
        self.build()
        db = sqlite3.connect(self.model)
        db.execute("UPDATE roots SET payload='[]' WHERE path LIKE '%votes/HB-10.json'")
        db.commit(); db.close()
        repo = Repository(self.model); self.addCleanup(repo.close)
        with self.assertRaisesRegex(ValueError, 'root checksum mismatch'):
            repo.read(self.session / 'votes/HB-10.json')
        with self.assertRaisesRegex(ValueError, 'wrong session'):
            repo.related('2/votes/200')

    def test_missing_selected_csv_view_cannot_fall_back_to_stale_raw_input(self):
        self.build()
        db = sqlite3.connect(self.model)
        db.execute("DELETE FROM root_edges WHERE path='input/committees'")
        db.execute("DELETE FROM roots WHERE path='input/committees'")
        db.commit(); db.close()
        with patch.dict(os.environ, {'CAPITOL_RELATIONSHIPS': str(self.model)}):
            with self.assertRaisesRegex(ValueError, 'Missing relationship source view'):
                source_csv(self.committees)

    def test_current_source_assignment_requires_known_committee(self):
        self.committees.write_text('sourceId,committeeKey,displayName\n21,another,Other\n')
        with self.assertRaisesRegex(ValueError, 'Unknown committee assignment'): self.build()
