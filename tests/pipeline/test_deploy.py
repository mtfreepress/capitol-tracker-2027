from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.pipeline.deploy import build_deploy_manifest, build_manifest, cache_control, diff_manifests
from scripts.pipeline.deploy_documents import build_document_manifest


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

    def test_documents_have_an_independent_deploy_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            documents = root / "documents"
            public = root / "public"
            (documents / "amendments/HB-1").mkdir(parents=True)
            public.mkdir()
            (documents / "amendments/HB-1/test.pdf").write_bytes(b"%PDF-test")
            (public / "document-index.json").write_text("{}")
            (public / "unrelated.png").write_bytes(b"image")

            manifest = build_document_manifest(documents, public)

            self.assertIn("amendments/HB-1/test.pdf", manifest)
            self.assertIn("document-index.json", manifest)
            self.assertNotIn("unrelated.png", manifest)

    def test_next_data_uses_short_browser_cache(self) -> None:
        self.assertEqual(
            cache_control("_next/data/build-id/governor.json"),
            "public,max-age=120",
        )
        self.assertEqual(
            cache_control("_next/static/chunks/main.js"),
            "public,max-age=31536000,immutable",
        )
        self.assertEqual(
            cache_control("governor/index.html"),
            "public,max-age=0,must-revalidate",
        )


if __name__ == "__main__":
    unittest.main()
