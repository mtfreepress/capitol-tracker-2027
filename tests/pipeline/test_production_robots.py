import io
import unittest
from unittest.mock import Mock

from scripts.pipeline.production_robots import merge, install, SITEMAP


class ProductionRobotsTest(unittest.TestCase):
    def test_preserves_other_projects_agent_groups_and_staging_restrictions(self):
        old = 'User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /other-project/\nDisallow: /capitol-tracker-2027-next/\n'
        result = merge(old)
        self.assertTrue(result.startswith(old))
        self.assertEqual(result.count('Sitemap: ' + SITEMAP), 1)
        self.assertEqual(merge(result), result)

    def test_existing_production_block_requires_review(self):
        for rule in ['/', '/capitol-tracker-2027/']:
            with self.subTest(rule=rule), self.assertRaisesRegex(ValueError, 'block production'):
                merge('User-agent: *\nDisallow: ' + rule + '\n')

    def test_plan_never_writes_and_explicit_apply_uses_conditional_write(self):
        client = Mock()
        old = b'User-agent: *\nDisallow: /capitol-tracker-2027-next/\n'
        client.get_object.side_effect = lambda **kwargs: {'Body': io.BytesIO(old), 'ETag': 'old-etag'}
        plan = install(client)
        self.assertTrue(plan['changed']); self.assertFalse(plan['applied'])
        client.put_object.assert_not_called()
        self.assertTrue(install(client, apply=True)['applied'])
        self.assertEqual(client.put_object.call_args.kwargs['IfMatch'], 'old-etag')

    def test_nonmissing_read_failures_do_not_authorize_a_write(self):
        from botocore.exceptions import ClientError
        client = Mock(); client.get_object.side_effect = ClientError({'Error': {'Code': 'AccessDenied'}}, 'GetObject')
        with self.assertRaises(ClientError): install(client, apply=True)
        client.put_object.assert_not_called()
