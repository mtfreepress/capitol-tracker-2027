from __future__ import annotations

import tempfile
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.pipeline import deploy, deploy_documents
from scripts.pipeline.deploy import build_deploy_manifest, build_manifest, cache_control, diff_manifests, read_remote_manifest, upload_changed
from scripts.pipeline.deploy_documents import build_document_manifest


class DeployManifestTest(unittest.TestCase):
    def test_missing_build_or_release_cannot_be_deployed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "index.html"):
                build_deploy_manifest(root, root / "artifacts")
            (root / "index.html").write_text("site")
            with self.assertRaisesRegex(ValueError, "release pointer"):
                build_deploy_manifest(root, root / "artifacts")
            artifacts = root / "artifacts"
            artifacts.mkdir()
            for release_id in ("missing", "../outside", "/absolute"):
                with self.subTest(release_id=release_id):
                    (artifacts / "current.json").write_text(json.dumps({"releaseId": release_id}))
                    with self.assertRaises(ValueError):
                        build_deploy_manifest(root, artifacts)

    def test_remote_read_errors_fail_closed(self) -> None:
        for stderr in ("AccessDenied (403)", "Unable to locate credentials", "connection failed"):
            with self.subTest(stderr=stderr), patch.object(deploy, "run", return_value=subprocess.CompletedProcess([], 1, "", stderr)):
                with self.assertRaises(RuntimeError):
                    read_remote_manifest("bucket", "prefix")
        with patch.object(deploy, "run", return_value=subprocess.CompletedProcess([], 1, "", "HeadObject (404) Not Found")):
            self.assertEqual(read_remote_manifest("bucket", "prefix"), {})
        with patch.object(deploy, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaises(ValueError):
                read_remote_manifest("bucket", "prefix")

    def test_pointer_upload_follows_release_files(self) -> None:
        manifest = {
            key: {"source": key, "contentType": "application/json"}
            for key in ("data/current.json", "data/releases/abc/manifest.json", "index.html", "page-bills/abc.json")
        }
        with patch.object(deploy, "run") as run:
            upload_changed(manifest, list(manifest), "bucket", "prefix")
        destinations = [call.args[0][4] for call in run.call_args_list]
        self.assertEqual(destinations[-1], "s3://bucket/prefix/data/current.json")
        self.assertLess(destinations.index("s3://bucket/prefix/page-bills/abc.json"), destinations.index("s3://bucket/prefix/index.html"))

    def test_unchanged_site_performs_no_remote_mutations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.json"
            manifest = {"index.html": {"sha256": "same", "bytes": 10}}
            with (
                patch("sys.argv", ["deploy", "--bucket", "bucket", "--report", str(report)]),
                patch.object(deploy, "build_deploy_manifest", return_value=manifest),
                patch.object(deploy, "read_remote_manifest", return_value=manifest),
                patch.object(deploy, "run") as run,
            ):
                deploy.main()
            run.assert_not_called()
            result = json.loads(report.read_text())
            self.assertEqual(result["changedFiles"], 0)
            self.assertEqual(result["changedBytes"], 0)
            self.assertEqual(result["status"], "succeeded")

    def test_unchanged_documents_perform_no_remote_mutations(self) -> None:
        manifest = {"bill-texts/HB-1.pdf": {"sha256": "same", "bytes": 10}}
        with (
            patch("sys.argv", ["deploy-documents", "--bucket", "bucket"]),
            patch.object(deploy_documents, "build_document_manifest", return_value=manifest),
            patch.object(deploy_documents, "read_remote_manifest", return_value=manifest),
            patch.object(deploy, "run") as run,
        ):
            deploy_documents.main()
        run.assert_not_called()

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
            (current / "manifest.json").write_text('{"releaseId":"current-release","files":{}}')
            (old / "manifest.json").write_text("{}")
            (artifacts / "current.json").write_text('{"releaseId":"current-release"}')

            manifest = build_deploy_manifest(site, artifacts)

            self.assertEqual(sum(key.startswith("data/manifests/") for key in manifest), 1)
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
            (public / "bills-with-amendments.txt").write_text("HB-1\n")

            with patch.object(deploy, "sha256", wraps=deploy.sha256) as digest:
                manifest = build_document_manifest(documents, public)
            self.assertEqual(digest.call_count, 3)

            self.assertIn("amendments/HB-1/test.pdf", manifest)
            self.assertIn("document-index.json", manifest)
            self.assertNotIn("unrelated.png", manifest)

    def test_astro_hashed_assets_are_immutable(self):
        self.assertEqual(cache_control('_astro/BillTable.abc123.js'), 'public,max-age=31536000,immutable')
        self.assertEqual(cache_control('index.html'), 'public,max-age=0,must-revalidate')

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
