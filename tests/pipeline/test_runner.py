import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest.mock import patch

from packages.data.progress import generate_progress
from packages.data.release import require_entity_key
from packages.interface.cache import HttpArtifactCache
from packages.interface.documents import DOCUMENT_TYPES, DocumentAcquirer, DocumentFolderNotFound
from packages.interface.session import load_session_config
from scripts.pipeline.crawlers import prepare
from scripts.pipeline.run import copy_workspace
from scripts.pipeline.staging_robots import merge
from scripts.pipeline import site_versions


class MemoryStore:
    def __init__(self):
        self.objects = {}
        self.writes = []
    def get(self, key, path, optional=False):
        if key not in self.objects:
            if optional:
                return False
            raise FileNotFoundError(key)
        path.write_bytes(self.objects[key])
        return True
    def put(self, key, path):
        self.objects[key] = path.read_bytes()
        self.writes.append(key)


class RunnerReadinessTest(unittest.TestCase):
    def test_default_session_matches_current_pipeline_profile(self):
        default = json.loads(Path("config/session.json").read_text())
        self.assertEqual(default, json.loads(Path("config/session-2027.json").read_text()))
        self.assertEqual((default["sessionYear"], default["legislatureOrdinal"]), (2027, 70))

    def test_unknown_end_date_does_not_end_active_session(self):
        progress = generate_progress(identifier="HB 1", bill_type="house bill", first_chamber="house",
            actions=[{"key": "Introduced", "date": "01/04/2027", "billHolder": "house", "introduction": True}],
            sine_die_date=None, bill_type_steps={"house bill": ["introduced", "first committee", "first chamber"]},
            evaluation_date=date(2027, 2, 1))
        self.assertNotEqual(progress[1]["status"], "blocked")
        self.assertEqual(load_session_config(Path("config/session-2027.json")).sine_die_date, None)

    def test_apostrophes_in_names_are_safe_but_paths_are_not(self):
        self.assertEqual(require_entity_key("Natalie-Weeks-O'Neal"), "Natalie-Weeks-O'Neal")
        for key in ["../outside", "/absolute", "nested/key", "bad\\key"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                require_entity_key(key)

    def test_unchanged_cache_content_has_stable_persisted_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = HttpArtifactCache(Path(directory))
            cache.put_json("test", {"same": True})
            before = cache.index_path.read_bytes()
            cache.put_json("test", {"same": True})
            self.assertEqual(cache.index_path.read_bytes(), before)

    def test_isolated_workspace_omits_secrets_sources_legacy_and_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            source, destination = Path(directory) / "source", Path(directory) / "output"
            for name in ["config/session.json", ".env", ".aws/credentials", "src/data/old.json", "packages/interface/state/private.json",
                         "packages/interface/legacy/main.py", "packages/data/legacy/main.py", "public/bill-texts/large.pdf", "build/index.html", "src/components/keep.js"]:
                path = source / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text("original")
            (source / "node_modules").mkdir()
            copy_workspace(source, destination, {"sessionId": 3})
            self.assertEqual(json.loads((destination / "config/session.json").read_text())["sessionId"], 3)
            self.assertTrue((destination / "src/components/keep.js").exists())
            for name in [".env", ".aws", "src/data", "packages/interface/state", "packages/interface/legacy", "packages/data/legacy", "public/bill-texts", "build"]:
                self.assertFalse((destination / name).exists(), name)

    def test_staging_crawler_files_cover_cards_redirects_and_remove_copied_sitemaps(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ["index.html", "card/index.html", "calendar/index.html"]:
                path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('<html><head></head><body>data</body></html>')
            (root / "sitemap-0.xml").write_text("production URLs")
            result = prepare(root, "/capitol-tracker-2027-next")
            self.assertEqual(result["noindexPages"], 3)
            self.assertFalse(list(root.glob("sitemap*")))
            self.assertNotIn("Sitemap:", (root / "robots.txt").read_text())
            before = (root / "card/index.html").read_bytes()
            prepare(root, "/capitol-tracker-2027-next")
            self.assertEqual((root / "card/index.html").read_bytes(), before)
            prepare(root, "/capitol-tracker-2027", production=True, allow_indexing=True)
            self.assertNotIn("noindex", (root / "index.html").read_text())
            self.assertTrue((root / "sitemap.xml").exists())

    def test_root_robots_preserves_shared_host_restrictions_and_agent_groups(self):
        old = 'User-agent: BotA\nUser-agent: BotB\nDisallow: /other-project/\n\nUser-agent: *\nAllow: /\n'
        new = merge(old, "capitol-tracker-2027-next")
        self.assertIn('User-agent: BotA\nUser-agent: BotB\nDisallow: /capitol-tracker-2027-next/\nDisallow: /other-project/', new)
        self.assertEqual(new.count("Disallow: /capitol-tracker-2027-next/"), 2)
        self.assertNotIn("Disallow: /\n", new)
        self.assertEqual(merge(new, "capitol-tracker-2027-next"), new)

    def test_explicit_unpublished_folder_is_distinct_from_transport_or_pdf_404(self):
        with tempfile.TemporaryDirectory() as directory:
            acquirer = DocumentAcquirer.__new__(DocumentAcquirer)
            import threading
            acquirer.metrics_lock = threading.Lock()
            acquirer.http_metrics = {"requests": 0, "downloadedBytes": 0}
            url = "https://api.legmt.gov/docs/v1/documents/getBillVersions?billNumber=63"
            body = json.dumps({"className": "gov.legmt.logicaldoc.exception.FolderNotFoundException", "message": "not published"}).encode()
            def error(*args, **kwargs):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(body))
            with patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaises(DocumentFolderNotFound):
                    acquirer.request_sync("GET", url, response_type="json")
                with self.assertRaises(urllib.error.HTTPError):
                    acquirer.request_sync("GET", url, response_type="bytes")

    def test_hosted_versions_are_deduplicated_and_checksum_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); workspace = root / "workspace"
            (workspace / "build-astro").mkdir(parents=True)
            (workspace / "build-astro/index.html").write_text("version one")
            artifacts = workspace / ".artifacts"; (artifacts / "releases/abc").mkdir(parents=True)
            (artifacts / "releases/abc/manifest.json").write_text('{"releaseId":"abc","files":{}}')
            (artifacts / "current.json").write_text('{"releaseId":"abc"}')
            store = MemoryStore()
            first = site_versions.save(store, workspace, configuration={"sessionId": 3}, source_snapshot="0" * 64, revision="commit")
            self.assertIsNone(site_versions.current(store))
            site_versions.activate(store, first["versionId"])
            version = site_versions.current(store)
            again = site_versions.save(store, workspace, configuration={"sessionId": 3}, source_snapshot="0" * 64, revision="commit")
            self.assertEqual(again["uploadObjects"], 0)
            before = len(store.writes); site_versions.activate(store, first["versionId"])
            self.assertEqual(len(store.writes), before)
            site_versions.download(store, version, root / "restored")
            self.assertEqual((root / "restored/index.html").read_text(), "version one")
            digest = version["files"]["index.html"]["sha256"]
            store.objects[f"objects/{digest}"] = b"corrupt"
            with self.assertRaises(ValueError):
                site_versions.download(store, version, root / "corrupt")
