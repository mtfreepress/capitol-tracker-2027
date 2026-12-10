import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from scripts.pipeline.run_summary import summary

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    # BaseLoader preserves GitHub's `on` key instead of treating it as YAML 1.1 true.
    return yaml.load((ROOT / '.github/workflows' / name).read_text(), Loader=yaml.BaseLoader)


class WorkflowTest(unittest.TestCase):
    def test_pr_checks_cannot_fetch_live_data_or_deploy(self):
        data = workflow('checks.yml')
        self.assertIn('pull_request', data['on'])
        self.assertEqual(data['permissions'], {'contents': 'read'})
        steps = data['jobs']['contracts-and-components']['steps']
        commands = '\n'.join(step.get('run', '') for step in steps)
        self.assertIn('npm run pipeline:test', commands)
        self.assertIn('npm test', commands)
        for forbidden in ['secrets.', 'configure-aws-credentials', 'pipeline:run', '--deploy']:
            self.assertNotIn(forbidden, json.dumps(data))

    def test_production_workflow_is_manual_and_preview_has_no_credentials(self):
        data = workflow('production.yml')
        self.assertEqual(set(data['on']), {'workflow_dispatch'})
        self.assertEqual(data['on']['workflow_dispatch']['inputs']['operation']['default'], 'preview')
        credentials = [step for step in data['jobs']['production']['steps'] if 'secrets.' in json.dumps(step)]
        self.assertEqual(len(credentials), 1)
        self.assertEqual(credentials[0]['if'], "inputs.operation == 'publish' || inputs.operation == 'rollback'")
        self.assertEqual(data['concurrency']['cancel-in-progress'], 'false')

    def test_dispatch_commands_only_write_when_explicitly_selected(self):
        steps = workflow('production.yml')['jobs']['production']['steps']
        validate = next(step['run'] for step in steps if step.get('name') == 'Validate operation')
        command = next(step['run'] for step in steps if step.get('name') == 'Run selected production operation')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); npm = root / 'npm'; recorded = root / 'args.json'
            npm.write_text('#!/usr/bin/env python3\nimport json,os,sys\nfrom pathlib import Path\nPath(os.environ["RECORDED_ARGS"]).write_text(json.dumps(sys.argv[1:]))\n')
            npm.chmod(0o755)
            for operation, reconcile, suffix in [
                ('preview', 'false', []), ('preview', 'true', ['--reconcile']),
                ('publish', 'false', ['--deploy']), ('publish', 'true', ['--deploy', '--reconcile']),
                ('rollback', 'false', ['--deploy', '--rollback']),
            ]:
                with self.subTest(operation=operation, reconcile=reconcile):
                    env = {**os.environ, 'PATH': str(root) + os.pathsep + os.environ['PATH'], 'OPERATION': operation,
                           'RECONCILE': reconcile, 'RECORDED_ARGS': str(recorded)}
                    subprocess.run(['bash', '-ec', validate], env=env, check=True, capture_output=True)
                    subprocess.run(['bash', '-ec', command], env=env, check=True, capture_output=True)
                    self.assertEqual(json.loads(recorded.read_text()), ['run', 'pipeline:run', '--', '--environment', 'production', *suffix])
            for operation, reconcile in [('other', 'false'), ('rollback', 'true')]:
                result = subprocess.run(['bash', '-ec', validate], env={**os.environ, 'OPERATION': operation, 'RECONCILE': reconcile}, capture_output=True)
                self.assertNotEqual(result.returncode, 0)

    def test_production_policy_scopes_object_writes_to_production_only(self):
        policy = json.loads((ROOT / 'infrastructure/production-policy.json').read_text())
        writes = [s for s in policy['Statement'] if isinstance(s['Action'], list) and 's3:PutObject' in s['Action']]
        self.assertEqual(len(writes), 1)
        self.assertEqual(set(writes[0]['Resource']), {
            'arn:aws:s3:::projects.montanafreepress.org/capitol-tracker-2027/*',
            'arn:aws:s3:::projects.montanafreepress.org/_pipeline/capitol-tracker-2027/production/session-3/*',
        })

    def test_staging_scheduler_remains_opt_in(self):
        data = workflow('pipeline-v2.yml')
        self.assertEqual(set(data['on']), {'workflow_dispatch'})
        self.assertEqual(data['jobs']['update-build-deploy']['if'], "github.event_name == 'workflow_dispatch' || vars.CAPITOL_STAGING_ENABLED == 'true'")

    def test_summary_distinguishes_preview_plan_from_publication(self):
        result = summary({'status': 'succeeded', 'environment': 'production', 'deployed': False, 'deployRequested': False,
                          'site': {'changedFiles': 10, 'changedBytes': 50}})
        self.assertIn('production', result)
        self.assertIn('planned', result.lower())
        self.assertIn('deployed: False', result)

    def test_failed_publication_does_not_claim_no_writes_after_document_upload(self):
        result = summary({'status': 'failed', 'environment': 'production', 'deployRequested': True,
                          'deployed': False, 'documents': {'status': 'succeeded', 'changedFiles': 1, 'changedBytes': 100}})
        self.assertIn('Upload attempts', result)
        self.assertNotIn('no AWS writes', result)
