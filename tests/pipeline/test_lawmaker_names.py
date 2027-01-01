import hashlib
import json
import unittest

from scripts.pipeline.lawmaker_names import active_names, load_index


class NameFeedTest(unittest.TestCase):
    def test_resolves_and_verifies_release(self):
        raw = json.dumps([{"name": "Pat O'Neil", "chamber": "house", "isActive": True},
                          {"name": "Jo Doe", "chamber": "senate", "isActive": True},
                          {"name": "Former", "chamber": "house", "isActive": False}]).encode()
        digest = hashlib.sha256(raw).hexdigest()
        entry = {"sha256": digest, "object": f"../objects/{digest}.json"}
        manifest = json.dumps({"releaseId": "abc", "files": {"data/indexes/lawmakers.json": entry}}).encode()
        checksum = hashlib.sha256(manifest).hexdigest()
        pointer = {"storageVersion": 2, "releaseId": "abc", "manifestSha256": checksum,
                   "manifest": f"manifests/{checksum}.json"}
        files = {"site/data/current.json": json.dumps(pointer).encode(),
                 f"site/data/manifests/{checksum}.json": manifest, f"site/data/objects/{digest}.json": raw}
        index = load_index("site/", files.__getitem__)
        self.assertEqual(active_names(index), ["Jo Doe", "Pat O'Neil"])
        self.assertEqual(active_names(index, "house"), ["Pat O'Neil"])
        files[f"site/data/objects/{digest}.json"] = b"[]"
        with self.assertRaisesRegex(ValueError, "Checksum"):
            load_index("site", files.__getitem__)
