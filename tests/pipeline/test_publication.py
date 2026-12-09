import argparse
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages.data import publication as pub
from scripts.pipeline import deploy, site_versions
from tests.pipeline.test_runner import MemoryStore


class PublicationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        (self.site / 'index.html').write_text('unchanged site')

    def release(self, identity, **changes):
        artifacts = self.root / identity
        root = artifacts / 'releases' / identity
        files = {'data/bills/hb-10.json': {'title': 'HB 10'},
                 'data/bills/hb-11.json': {'title': 'HB 11'},
                 'data/header.json': {'updated': 1},
                 'data/documents/list.txt': 'HB 10\n'}
        files.update(changes)
        entries = {}
        for logical, value in files.items():
            path = root / logical
            raw = value.encode() if isinstance(value, str) else pub.encode(value)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            entries[logical] = {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        pub.write(root / 'manifest.json', pub.encode({'schemaVersion': '1.0.0', 'releaseId': identity, 'files': entries}))
        pub.write(artifacts / 'current.json', pub.encode({'releaseId': identity, 'manifest': f'releases/{identity}/manifest.json'}))
        return artifacts

    def published(self, artifacts, destination):
        manifest = deploy.build_deploy_manifest(self.site, artifacts)
        for key, item in manifest.items():
            path = destination / key
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item['source'], path)
        return manifest

    def test_only_changed_entities_are_uploaded_across_release_ids(self):
        first = deploy.build_deploy_manifest(self.site, self.release('first'))
        second = deploy.build_deploy_manifest(self.site, self.release('second', **{'data/bills/hb-10.json': {'title': 'Corrected'}}))
        changed, _ = deploy.diff_manifests(second, first)
        self.assertEqual(sum(key.startswith('data/objects/') for key in changed), 1)
        self.assertEqual(sum(key.startswith('data/manifests/') for key in changed), 1)
        self.assertIn('data/current.json', changed)
        self.assertNotIn('index.html', changed)
        self.assertEqual(len(changed), 3)
        self.assertEqual(deploy.diff_manifests(second, second), ([], []))
        self.assertFalse(any('/releases/' in key for key in second))

    def test_shared_bytes_deduplicate_but_keep_mime_types(self):
        artifacts = self.release('shared', **{'data/header.json': {'title': 'HB 10'}, 'data/documents/list.txt': pub.encode({'title': 'HB 10'}).decode()})
        manifest = deploy.build_deploy_manifest(self.site, artifacts)
        objects = {key: item for key, item in manifest.items() if key.startswith('data/objects/')}
        self.assertEqual(len(objects), 3)
        text = next(item for key, item in objects.items() if key.endswith('.txt'))
        self.assertEqual(text['contentType'], 'text/plain')
        for key in objects:
            self.assertIn('immutable', deploy.cache_control(key))
        again = deploy.build_deploy_manifest(self.site, artifacts)
        self.assertEqual(manifest, again)

    def test_both_public_layouts_materialize_and_restore_exactly(self):
        artifacts = self.release('legacy')
        for version in (1, 2):
            with self.subTest(version=version):
                public = self.root / f'public-{version}'
                if version == 1:
                    public.mkdir()
                    shutil.copytree(artifacts, public / 'data')
                    shutil.copyfile(self.site / 'index.html', public / 'index.html')
                else:
                    self.published(artifacts, public)
                pointer, _, files = pub.read_graph(public / 'data')
                self.assertEqual(pointer.get('storageVersion', 1), version)
                self.assertEqual(len(files), 4)
                target = self.root / f'local-{version}'
                pub.materialize(public / 'data', target)
                self.assertEqual((target / 'releases/legacy/manifest.json').read_bytes(), (artifacts / 'releases/legacy/manifest.json').read_bytes())
                snapshot = deploy.build_deploy_manifest(public, public / 'data', published_snapshot=True)
                self.assertEqual(snapshot, deploy.build_manifest(((public, ''),)))
                with self.assertRaisesRegex(ValueError, 'already exist'):
                    pub.materialize(public / 'data', target)

    def test_tampered_objects_and_manifests_fail_validation(self):
        public = self.root / 'public'
        self.published(self.release('test'), public)
        pointer, _, files = pub.read_graph(public / 'data')
        body = next(iter(files.values()))
        original = body.read_bytes()
        body.write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            pub.read_graph(public / 'data')
        body.write_bytes(original)
        manifest = public / 'data' / pointer['manifest']
        manifest.write_bytes(manifest.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            pub.read_graph(public / 'data')

    def test_invalid_source_checksum_or_path_fails_before_publication(self):
        artifacts = self.release('bad')
        manifest = artifacts / 'releases/bad/manifest.json'
        value = json.loads(manifest.read_text())
        value['files']['../outside.json'] = next(iter(value['files'].values()))
        manifest.write_bytes(pub.encode(value))
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            deploy.build_deploy_manifest(self.site, artifacts)
        del value['files']['../outside.json']
        manifest.write_bytes(pub.encode(value))
        (artifacts / 'releases/bad/data/header.json').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            deploy.build_deploy_manifest(self.site, artifacts)

    def test_upload_order_objects_manifest_html_pointer(self):
        keys = ['data/current.json', 'index.html', 'data/manifests/' + 'b'*64 + '.json', 'data/objects/' + 'a'*64 + '.json']
        manifest = {key: {'source': key, 'contentType': 'application/json'} for key in keys}
        with patch.object(deploy, 'run') as run:
            deploy.upload_changed(manifest, keys, 'bucket', 'prefix')
        order = [call.args[0][3] for call in run.call_args_list]
        self.assertEqual(order, list(reversed(keys)))

    def test_history_retained_and_force_does_not_forget_remote_objects(self):
        artifacts = self.release('next')
        local = deploy.build_deploy_manifest(self.site, artifacts)
        remote = {**local, 'data/objects/' + 'f'*64 + '.json': {'sha256': 'f'*64, 'bytes': 50}, 'data/releases/old/manifest.json': {'sha256': 'e'*64, 'bytes': 20}, 'obsolete.html': {'sha256': 'd'*64, 'bytes': 10}}
        args = argparse.Namespace(site=self.site, artifacts=artifacts, bucket='bucket', prefix='prefix', manifest_output=None, remote_manifest=None, dry_run=False, retain_removed=False, force=True, distribution_id=None)
        report = {}
        with patch.object(deploy, 'read_remote_manifest', return_value=remote), patch.object(deploy, 'upload_changed') as upload, patch.object(deploy, 'delete_removed') as delete, patch.object(deploy, 'upload_manifest') as save:
            deploy.deploy_site(args, report)
        self.assertEqual(set(upload.call_args.args[1]), set(local))
        self.assertEqual(delete.call_args.args[0], ['obsolete.html'])
        self.assertIn('data/releases/old/manifest.json', save.call_args.args[0])
        self.assertEqual(report['canonical']['uploadedObjects'], 4)

    def test_hosted_snapshot_restores_complete_public_graph(self):
        workspace = self.root / 'workspace'
        shutil.copytree(self.site, workspace / 'build-astro')
        shutil.copytree(self.release('snapshot'), workspace / '.artifacts')
        store = MemoryStore()
        saved = site_versions.save(store, workspace, configuration={}, source_snapshot='0'*64, revision='test')
        site_versions.activate(store, saved['versionId'])
        restored = self.root / 'restored'
        site_versions.download(store, site_versions.current(store), restored)
        self.assertEqual(len(pub.read_graph(restored / 'data')[2]), 4)
