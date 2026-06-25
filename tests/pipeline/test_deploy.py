from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.deploy import build_deploy_manifest, build_manifest, diff_manifests


class DeployManifestTest(unittest.TestCase):
    def test_only_content_changes_are_selected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "same.html").write_text("same")
            (root / "changed.html").write_text("new")
            local = build_manifest(((root, ""),))
            remote = {
                "same.html": {"sha256": local["same.html"]["sha256"]},
                "changed.html": {"sha256": "old"},
                "removed.html": {"sha256": "old"},
            }
            changed, deleted = diff_manifests(local, remote)
            self.assertEqual(changed, ["changed.html"])
            self.assertEqual(deleted, ["removed.html"])

    def test_only_current_release_is_deployed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            site = root / "site"
            artifacts = root / "artifacts"
            site.mkdir()
            (site / "index.html").write_text("site")
            current = artifacts / "releases" / "current-release"
            old = artifacts / "releases" / "old-release"
            current.mkdir(parents=True)
            old.mkdir(parents=True)
            (current / "manifest.json").write_text("{}")
            (old / "manifest.json").write_text("{}")
            (artifacts / "current.json").write_text('{"releaseId":"current-release"}')

            manifest = build_deploy_manifest(site, artifacts)

            self.assertIn("data/releases/current-release/manifest.json", manifest)
            self.assertNotIn("data/releases/old-release/manifest.json", manifest)


if __name__ == "__main__":
    unittest.main()
