from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from packages.interface.documents import DOCUMENT_TYPES
from packages.interface.persistence import (
    S3Store, encode, inventory, publish, restore, validate_manifest,
)

IDENTITY = {"sessionId": 2, "sessionOrdinal": 20251, "legislatureOrdinal": 69, "sessionYear": 2025}


class DiskStore:
    def __init__(self, root):
        self.root = root
        self.writes = []
        self.fail_key = None

    def get(self, key, destination, *, optional=False):
        path = self.root / key
        if optional and not path.exists():
            return False
        shutil.copyfile(path, destination)
        return True

    def put(self, key, source):
        if key == self.fail_key:
            raise RuntimeError("upload failed")
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        self.writes.append(key)


class PersistenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state, self.docs = self.root / "state", self.root / "documents"
        self.store = DiskStore(self.root / "remote")
        self.write(self.state / "sessions/2/bills/list.json", [{"billType": "HB", "billNumber": 1}])
        self.write(self.state / "sessions/2/bills/records/HB-1.json", {"id": 1})
        self.write(self.state / "legislators/lookup.json", {})
        for kind in ("votes", "executive-actions"):
            self.write(self.state / f"sessions/2/{kind}/HB-1.json", [])
        for kind in DOCUMENT_TYPES:
            items = [{"id": 1, "fileName": "bill.pdf"}] if kind == "bill-texts" else []
            self.write(self.state / f"sessions/2/documents/metadata/{kind}/HB-1.json", items)
        self.pdf = self.docs / "bill-texts/HB-1/bill.pdf"
        self.pdf.parent.mkdir(parents=True)
        self.pdf.write_bytes(b"%PDF-original")
        self.destination = self.root / "restored"

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encode(value))

    def publish(self, **kwargs):
        return publish(self.store, self.state, self.docs, IDENTITY, **kwargs)

    def test_round_trip_and_identical_publish_has_zero_writes(self):
        first = self.publish()
        self.assertEqual(self.store.writes[-1], "current.json")
        self.assertLess(first["uploadObjects"], first["files"])  # shared empty JSON objects
        self.store.writes.clear()
        again = self.publish()
        self.assertTrue(again["unchanged"])
        self.assertEqual(again["uploadBytes"], 0)
        self.assertEqual(self.store.writes, [])
        restore(self.store, self.destination, IDENTITY)
        expected, _ = inventory(self.state, self.docs, IDENTITY)
        actual, _ = inventory(self.destination / "state", self.destination / "documents", IDENTITY)
        self.assertEqual(actual, expected)

    def test_only_changed_blob_uploads_and_prior_snapshot_survives(self):
        first = self.publish()
        self.store.writes.clear()
        self.pdf.write_bytes(b"%PDF-changed")
        second = self.publish()
        self.assertEqual(second["uploadObjects"], 1)
        pointer = json.loads((self.store.root / "current.json").read_bytes())
        self.assertEqual(pointer["previousSnapshotId"], first["snapshotId"])
        self.assertTrue((self.store.root / f"snapshots/{first['snapshotId']}.json").exists())

    def test_failed_upload_keeps_prior_pointer(self):
        self.publish()
        pointer = (self.store.root / "current.json").read_bytes()
        self.pdf.write_bytes(b"%PDF-changed")
        self.store.fail_key = "current.json"
        with self.assertRaises(RuntimeError):
            self.publish()
        self.assertEqual((self.store.root / "current.json").read_bytes(), pointer)
        restore(self.store, self.destination, IDENTITY)
        self.assertEqual((self.destination / "documents/bill-texts/HB-1/bill.pdf").read_bytes(), b"%PDF-original")

    def test_failed_object_upload_never_publishes_manifest_or_pointer(self):
        import hashlib
        self.store.fail_key = "objects/" + hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        with self.assertRaises(RuntimeError):
            self.publish()
        self.assertFalse((self.store.root / "current.json").exists())
        self.assertFalse((self.store.root / "snapshots").exists())

    def test_restore_requires_existing_snapshot_and_complete_source_files(self):
        with self.assertRaises(FileNotFoundError):
            restore(self.store, self.destination, IDENTITY)
        first = self.publish()
        path = self.store.root / f"snapshots/{first['snapshotId']}.json"
        manifest = json.loads(path.read_bytes())
        del manifest["files"]["state/sessions/2/votes/HB-1.json"]
        import hashlib
        raw = encode(manifest)
        snapshot_id = hashlib.sha256(raw).hexdigest()
        (self.store.root / f"snapshots/{snapshot_id}.json").write_bytes(raw)
        (self.store.root / "current.json").write_bytes(encode({"snapshotId": snapshot_id}))
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            restore(self.store, self.destination, IDENTITY)
        self.assertFalse(self.destination.exists())

    def test_corrupt_objects_or_manifest_never_expose_restore(self):
        first = self.publish()
        manifest = self.store.root / f"snapshots/{first['snapshotId']}.json"
        original = manifest.read_bytes()
        manifest.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "manifest checksum"):
            restore(self.store, self.destination, IDENTITY)
        manifest.write_bytes(original)
        item = json.loads(original)["files"]["documents/bill-texts/HB-1/bill.pdf"]
        (self.store.root / f"objects/{item['sha256']}").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "checksum/size"):
            restore(self.store, self.destination, IDENTITY)
        self.assertFalse(self.destination.exists())

    def test_rejects_wrong_session_existing_destination_and_missing_archive(self):
        self.publish()
        with self.assertRaisesRegex(ValueError, "session"):
            restore(self.store, self.destination, {**IDENTITY, "sessionId": 3})
        self.destination.mkdir()
        with self.assertRaisesRegex(ValueError, "must not exist"):
            restore(self.store, self.destination, IDENTITY)
        self.pdf.unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.publish()

    def test_rejects_symlinks_and_traversal(self):
        (self.state / "escape").symlink_to(self.pdf)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.publish()
        for key in ("state/../../escape", "/state/file", "documents/../escape", "state//file", "other/file", "state/a\\b"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_manifest({"schemaVersion": 1, "session": IDENTITY,
                                   "files": {key: {"sha256": "a" * 64, "bytes": 1}}}, IDENTITY)

    def test_dry_run_has_zero_writes(self):
        result = self.publish(dry_run=True)
        self.assertGreater(result["uploadBytes"], 0)
        self.assertFalse(self.store.root.exists())

    def test_s3_missing_is_distinct_from_access_denied(self):
        from botocore.exceptions import ClientError
        client = MagicMock()
        store = S3Store("example-bucket", "private/source-state/session-2", client=client)
        for code, missing in (("404", True), ("NoSuchKey", True), ("403", False), ("AccessDenied", False)):
            client.download_file.side_effect = ClientError({"Error": {"Code": code}}, "GetObject")
            if missing:
                self.assertFalse(store.get("current.json", self.root / "download", optional=True))
            else:
                with self.assertRaises(ClientError):
                    store.get("current.json", self.root / "download", optional=True)

    def test_s3_upload_is_encrypted_and_scoped(self):
        client = MagicMock()
        store = S3Store("example-bucket", "private/source-state/session-2", client=client)
        store.put("current.json", self.pdf)
        args = client.upload_file.call_args
        self.assertEqual(args.args[1:], ("example-bucket", "private/source-state/session-2/current.json"))
        self.assertEqual(args.kwargs["ExtraArgs"]["ServerSideEncryption"], "AES256")

    def test_source_comparison_ignores_cache_but_detects_document_changes(self):
        from scripts.pipeline.compare_sources import compare, fingerprints
        left = fingerprints(self.state, self.docs, IDENTITY)
        self.write(self.state / "http/index.json", {"fetched_at": "later"})
        right = fingerprints(self.state, self.docs, IDENTITY)
        self.assertTrue(compare(left, right)["equal"])
        self.pdf.write_bytes(b"%PDF-replaced")
        changed = compare(left, fingerprints(self.state, self.docs, IDENTITY))
        self.assertFalse(changed["equal"])
        self.assertEqual(changed["changed"], ["documents/bill-texts/HB-1/bill.pdf"])
        difference = compare({"removed": "a"}, {"added": "a"})
        self.assertEqual(difference["added"], ["added"])
        self.assertEqual(difference["removed"], ["removed"])

    def test_s3_requires_scoped_prefix(self):
        for prefix in ("", "/", "../site", "site/../state", "site//state"):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                S3Store("example-bucket", prefix)


if __name__ == "__main__":
    unittest.main()
