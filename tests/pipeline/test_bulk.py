import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from packages.interface.bulk import paged_search, group_records
from packages.interface.cache import HttpArtifactCache
from scripts.pipeline.prune_cache import prune


def page(rows, number, total, size=2):
    return {'content': rows, 'number': number, 'totalElements': total, 'size': size,
            'totalPages': (total + size - 1) // size, 'last': (number + 1) * size >= total,
            'numberOfElements': len(rows)}


class BulkPaginationTest(unittest.TestCase):
    def test_uses_page_numbers_and_reads_every_page(self):
        cache = Mock()
        cache.fetch_json.side_effect = [(page([{'id': 1}, {'id': 2}], 0, 3), True),
                                        (page([{'id': 3}], 1, 3), True)]
        self.assertEqual([r['id'] for r in paged_search(cache, 'key', 'https://example/search', {'billIds': [7]}, limit=2)], [1, 2, 3])
        self.assertTrue(cache.fetch_json.call_args_list[1].args[1].endswith('limit=2&offset=1'))

    def test_truncation_duplicates_and_drifting_totals_fail(self):
        cases = [[page([{'id': 1}], 0, 3)],
                 [page([{'id': 1}, {'id': 1}], 0, 2)],
                 [page([{'id': 1}, {'id': 2}], 0, 3), page([{'id': 3}, {'id': 4}], 1, 4)],
                 [page([{'id': 1}, {'id': 2}], 0, 3), page([{'id': 2}], 1, 3)]]
        for responses in cases:
            with self.subTest(responses=responses):
                cache = Mock(); cache.fetch_json.side_effect = [(r, True) for r in responses]
                with self.assertRaises(ValueError): paged_search(cache, 'key', 'url', {}, limit=2)

    def test_cache_keys_do_not_reuse_other_bill_filters(self):
        cache = Mock(); cache.fetch_json.return_value = (page([], 0, 0), True)
        for identity in [1, 2]: paged_search(cache, 'key', 'url', {'billIds': [identity]}, limit=2)
        self.assertNotEqual(*[call.args[0] for call in cache.fetch_json.call_args_list])
        paged_search(cache, 'key', 'url', {'billIds': [2]}, limit=3)
        paged_search(cache, 'key', 'other-url', {'billIds': [2]}, limit=2)
        self.assertEqual(len({call.args[0] for call in cache.fetch_json.call_args_list}), 4)

    def test_grouping_keeps_empty_bills_and_rejects_incomplete_ballots(self):
        rows = [{'id': 1, 'bill': {'id': 7}, 'sessionId': 3, 'legislatorVotes': []}]
        result = group_records(rows, [7, 8], 3, 'votes')
        self.assertEqual(result[8], [])
        self.assertEqual(group_records([{**rows[0], 'legislatorVotes': None}], [7], 3, 'votes')[7][0]['legislatorVotes'], None)
        for change in [{'sessionId': 2}, {'bill': {'id': 99}}, {'legislatorVotes': 'missing'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                group_records([{**rows[0], **change}], [7], 3, 'votes')


class CachePruneTest(unittest.TestCase):
    def test_only_unreferenced_blobs_are_removed_across_cache_namespaces(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = HttpArtifactCache(root)
            old = cache.put_json('one', {'old': 1})
            current = cache.put_json('one', {'new': 2})
            nested = HttpArtifactCache(root / 'host')
            other = nested.put_json('two', {'keep': 3})
            result = prune(root)
            self.assertEqual(result['removedObjects'], 1)
            self.assertFalse((root / old.path).exists())
            self.assertTrue((root / current.path).exists())
            self.assertTrue((root / 'host' / other.path).exists())
            self.assertEqual(prune(root)['removedObjects'], 0)

    def test_old_bulk_filters_can_be_retired_without_deleting_other_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); cache = HttpArtifactCache(root)
            old = cache.put_json('bulk/old', {'old': 1})
            current = cache.put_json('bulk/current', {'new': 2})
            unrelated = cache.put_json('roster', {'keep': 3})
            self.assertEqual(cache.retain_keys('bulk/', {'bulk/current'}), 1)
            self.assertEqual(prune(root)['removedObjects'], 1)
            self.assertFalse((root / old.path).exists())
            self.assertTrue((root / current.path).exists())
            self.assertTrue((root / unrelated.path).exists())

    def test_invalid_index_prevents_any_deletion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); cache = HttpArtifactCache(root)
            old = cache.put_json('one', {'old': 1}); cache.put_json('one', {'new': 2})
            index = json.loads(cache.index_path.read_text()); index['bad'] = {'path': '../../outside.json'}
            cache.index_path.write_text(json.dumps(index))
            with self.assertRaises(ValueError): prune(root)
            self.assertTrue((root / old.path).exists())


class BulkFailureTest(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_bulk_response_does_not_replace_prior_bill_stream(self):
        from unittest.mock import patch
        from packages.interface.votes import acquire_bulk_votes
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            previous = state / 'sessions/3/votes/HB-1.json'
            previous.parent.mkdir(parents=True); previous.write_text('[{"previous":true}]')
            with patch('packages.interface.bulk.paged_search', side_effect=ValueError('incomplete source')):
                with self.assertRaises(ValueError):
                    await acquire_bulk_votes(state=state, session_id=3, bills=[{'id': 7, 'billType': 'HB', 'billNumber': 1}])
            self.assertEqual(previous.read_text(), '[{"previous":true}]')
