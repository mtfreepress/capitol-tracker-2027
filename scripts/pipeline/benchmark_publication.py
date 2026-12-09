"""Measure a header-only release change against a complete cached session."""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from packages.data import publication as pub
from packages.data.validate import validate_release
from scripts.pipeline.deploy import build_deploy_manifest, diff_manifests


def benchmark(artifacts):
    pointer = json.loads((artifacts / 'current.json').read_text())
    source = artifacts / 'releases' / pointer['releaseId']
    with tempfile.TemporaryDirectory(prefix='capitol-publication-benchmark-') as temporary:
        root = Path(temporary)
        site = root / 'site'; site.mkdir(); (site / 'index.html').write_text('Unchanged benchmark page')
        before = build_deploy_manifest(site, artifacts)
        changed_artifacts = root / 'changed'
        changed = changed_artifacts / 'releases' / pointer['releaseId']
        # Atomic writes below replace links; archived source bytes remain untouched.
        shutil.copytree(source, changed, copy_function=os.link)
        header = changed / 'data/pages/header.json'
        value = json.loads(header.read_text())
        value['updateTime'] = '2027-01-01T00:00:00+00:00'
        pub.write(header, pub.encode(value))
        manifest = json.loads((changed / 'manifest.json').read_text())
        item = manifest['files']['data/pages/header.json']
        item.update(sha256=pub.digest(header), bytes=header.stat().st_size)
        fingerprint = hashlib.sha256()
        for logical, entry in sorted(manifest['files'].items()):
            fingerprint.update(logical.encode() + b'\0' + entry['sha256'].encode() + b'\n')
        identity = fingerprint.hexdigest()[:16]
        manifest.update(releaseId=identity, sourceFingerprint=fingerprint.hexdigest(), generatedAt=value['updateTime'])
        pub.write(changed / 'manifest.json', pub.encode(manifest))
        changed.rename(changed.parent / identity)
        changed = changed.parent / identity
        pub.write(changed_artifacts / 'current.json', pub.encode({**pointer, 'releaseId': identity, 'manifest': f'releases/{identity}/manifest.json', 'generatedAt': value['updateTime']}))
        after = build_deploy_manifest(site, changed_artifacts)
        uploads, _ = diff_manifests(after, before)
        objects = [key for key in uploads if key.startswith('data/objects/')]
        assert len(objects) == 1, objects
        assert len(uploads) == 3, uploads
        assert not diff_manifests(after, after)[0]
        public = root / 'public'
        for key, entry in after.items():
            target = public / key; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(entry['source'], target)
        reconstructed = root / 'reconstructed'
        pub.materialize(public / 'data', reconstructed)
        errors = validate_release(reconstructed)
        if errors: raise ValueError(errors)
        canonical_bytes = sum(entry['bytes'] for entry in manifest['files'].values())
        old_upload = canonical_bytes + (changed / 'manifest.json').stat().st_size + (changed_artifacts / 'current.json').stat().st_size
        new_upload = sum(after[key]['bytes'] for key in uploads)
        return {'scenario': 'Only data/pages/header.json updateTime changes; site bytes fixed',
                'archivedReleaseId': pointer['releaseId'], 'changedReleaseId': identity,
                'logicalFiles': len(manifest['files']), 'canonicalBytes': canonical_bytes,
                'oldCanonicalUploadBytes': old_upload, 'newCanonicalUploadBytes': new_upload,
                'reductionPercent': round(100 * (1 - new_upload / old_upload), 2),
                'uploadedObjects': len(objects), 'uploadedObjectBytes': sum(after[key]['bytes'] for key in objects),
                'uploadedManifests': 1, 'uploadedPointers': 1, 'unchangedReplayUploadBytes': 0,
                'materializedDomainValidation': 'passed', 'scope': 'Canonical publication only; excludes changed HTML, source acquisition and PDFs'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, default=ROOT / '.artifacts')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    result = benchmark(args.artifacts)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
