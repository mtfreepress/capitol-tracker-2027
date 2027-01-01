"""Run the complete pipeline in an isolated workspace; remote publication is explicit."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from packages.interface.persistence import S3Store, current_snapshot, publish, restore, session_identity
from packages.interface.session import load_session_config
from scripts.pipeline import site_versions
from scripts.pipeline.crawlers import remove_remote_sitemaps

EXCLUDED = {".git", ".venv", "venv", "node_modules", ".artifacts", ".documents", ".pipeline-cache",
            ".deploy-stage", ".next", ".astro", "build", "build-astro", "out", "test-results",
            "playwright-report", "__pycache__", ".aws", ".codex", ".agents", ".DS_Store"}


def copy_workspace(source, destination, configuration):
    def ignore(directory, names):
        relative = Path(directory).relative_to(source).as_posix()
        skipped = {name for name in names if name in EXCLUDED or name.startswith(".env") or name.endswith((".egg-info", ".pyc"))}
        if relative == "packages/interface":
            skipped.update({"state", "legacy"})
        if relative == "packages/data":
            skipped.add("legacy")
        if relative == "src":
            skipped.add("data")
        if relative == "inputs":
            skipped.add("generated")
        if relative == "public":
            skipped.update({"bill-texts", "amendments", "fiscal-notes", "legal-notes", "veto-letters",
                            "document-index.json", "bills-with-amendments.txt", "bill-actions"})
        return skipped
    shutil.copytree(source, destination, ignore=ignore)
    (destination / "node_modules").symlink_to(source / "node_modules", target_is_directory=True)
    (destination / "config/session.json").write_text(json.dumps(configuration, indent=2) + "\n")


def run(args):
    started = monotonic()
    report = {"status": "running", "deployed": False, "deployRequested": args.deploy, "environment": args.environment,
              "phases": [], "reconcile": args.reconcile}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    def write():
        report["seconds"] = round(monotonic() - started, 3)
        args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    def phase(name, action):
        entry = {"name": name, "status": "running"}
        report["phases"].append(entry)
        write()
        print(f"\n{len(report['phases'])}. {name}", flush=True)
        before = monotonic()
        try:
            result = action()
            entry["status"] = "succeeded"
            if isinstance(result, dict):
                entry["result"] = result
            return result
        except BaseException as error:
            entry.update(status="failed", error=str(error))
            raise
        finally:
            entry["seconds"] = round(monotonic() - before, 3)
            write()
    write()
    configuration = json.loads(args.session_config.read_text())
    config = load_session_config(args.session_config)
    expected_prefix = "capitol-tracker-2027" if args.environment == "production" else "capitol-tracker-2027-next"
    args.prefix = args.prefix or expected_prefix
    args.source_prefix = args.source_prefix or "_pipeline/capitol-tracker-2027/" + ("production/" if args.environment == "production" else "") + f"session-{config.session_id}"
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", args.prefix):
        raise ValueError("Use an explicit safe deployment prefix")
    if args.deploy and args.prefix != expected_prefix:
        raise ValueError("Deployment prefix does not match the explicitly selected environment")
    if args.fail_phase and args.environment != "staging":
        raise ValueError("Failure injection is restricted to staging")
    if args.deploy:
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        if status.strip():
            raise ValueError("Commit the tested code before hosted deployment so its exact revision can be retained")
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if args.offline and (args.reconcile or not args.seed_state or not args.seed_documents):
        raise ValueError("Offline mode requires --seed-state and --seed-documents and cannot reconcile")
    if args.rollback and not args.deploy:
        raise ValueError("--rollback requires --deploy")
    if bool(args.seed_state) != bool(args.seed_documents):
        raise ValueError("Provide both seed roots")
    runs = ROOT / ".pipeline-cache/runs"
    runs.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix=f"session-{config.session_id}-", dir=runs)) / "workspace"
    phase("Prepare isolated code/configuration", lambda: copy_workspace(ROOT, workspace, configuration))
    report.update(workspace=str(workspace), sessionId=config.session_id, codeRevision=revision,
                  destination=f"s3://{args.bucket}/{args.prefix}")
    environment = {**os.environ, "CAPITOL_BASE_PATH": "/" + args.prefix, "BASE_PATH": "/" + args.prefix,
                   "CAPITOL_SDK_UPLOADS": "1",
                   "CAPITOL_DEPLOY_ENV": args.environment, "CAPITOL_ACQUISITION_MODE": "reconcile" if args.reconcile else "incremental"}
    environment.pop("CAPITOL_ASSET_PREFIX", None)
    environment.pop("PYTHONPATH", None)
    state = workspace / "packages/interface/state"
    documents = workspace / ".documents"
    identity = session_identity(workspace / "config/session.json")
    store = S3Store(args.bucket, args.source_prefix) if args.deploy else None
    versions = S3Store(args.bucket, args.source_prefix + "/hosted") if args.deploy else None
    source_snapshot, mutation_started, lock_owner = None, False, None
    def command(*items):
        subprocess.run([str(item) for item in items], cwd=workspace, env=environment, check=True)
    def deploy_documents(archive=documents, public=workspace / "public", force=False):
        command(sys.executable, "scripts/pipeline/deploy_documents.py", "--bucket", args.bucket, "--prefix", args.prefix,
                "--documents", archive, "--public", public, "--retain-removed", "--allow-empty",
                "--distribution-id", args.distribution, "--report", workspace / ".artifacts/document-deploy-report.json",
                *(["--force"] if force else []),
                *([] if args.deploy else ["--dry-run"]))
    def deploy_site(site=workspace / "build-astro", artifacts=workspace / ".artifacts", force=False):
        if args.fail_phase == "site-upload" and not force:
            if store:
                store.client.put_object(Bucket=args.bucket, Key=args.prefix + "/index.html",
                                        Body=b"<html><head><meta name='robots' content='noindex'></head><body>Staging recovery verification</body></html>",
                                        ContentType="text/html", CacheControl="no-store")
            raise RuntimeError("Injected staging upload failure after a mutable-object replacement")
        command(sys.executable, "scripts/pipeline/deploy.py", "--bucket", args.bucket, "--prefix", args.prefix,
                "--site", site, "--artifacts", artifacts, "--retain-removed", "--distribution-id", args.distribution,
                *(["--force", "--published-snapshot"] if force else []),
                *([] if args.deploy else ["--dry-run"]))
    def persist():
        nonlocal source_snapshot
        result = publish(store, state, documents, identity)
        source_snapshot = result["snapshotId"]
        return result
    def recover(version=None):
        version = version or site_versions.current(versions)
        if version is None:
            return {"status": "no prior hosted version; first deployment"}
        recovery = workspace.parent / "recovery"
        tree = recovery / "site"
        site_versions.download(versions, version, tree)
        restored = recovery / "sources"
        restore(store, restored, identity, snapshot_id=version["sourceSnapshot"])
        # A failed upload can change objects without updating its manifest. Force
        # restoration rather than trusting the last successful manifest's hashes.
        public = recovery / "public"
        public.mkdir()
        for name in ("document-index.json", "bills-with-amendments.txt"):
            if (tree / name).exists():
                (tree / name).rename(public / name)
        deploy_documents(restored / "documents", public, force=True)
        deploy_site(tree, tree / "data", force=True)
        return {"restoredVersion": version["versionId"]}
    try:
        if store:
            def lock():
                nonlocal lock_owner
                owner = str(uuid.uuid4())
                store.client.put_object(Bucket=args.bucket, Key=args.source_prefix + "/writer-lock.json",
                                        Body=json.dumps({"owner": owner}).encode(), IfNoneMatch="*", ServerSideEncryption="AES256")
                lock_owner = owner
                return {"serialized": True}
            phase("Acquire deployment writer lock", lock)
        if args.rollback:
            mutation_started = True
            version = site_versions.previous(versions)
            phase("Restore prior hosted site/data/documents", lambda: recover(version))
            phase("Record restored hosted version", lambda: site_versions.activate(versions, version["versionId"]))
            report.update(status="succeeded", deployed=True)
            return report
        if args.seed_state:
            phase("Load explicitly selected local source snapshot", lambda: (shutil.copytree(args.seed_state, state), shutil.copytree(args.seed_documents, documents)))
        elif store:
            def restore_state():
                with tempfile.TemporaryDirectory() as directory:
                    previous, _ = current_snapshot(store, Path(directory), identity)
                if previous is None:
                    return {"firstAcquisition": True}
                restored = workspace / ".pipeline-cache/restored"
                result = restore(store, restored, identity)
                state.parent.mkdir(parents=True, exist_ok=True)
                (restored / "state").rename(state)
                (restored / "documents").rename(documents)
                return result
            phase("Restore complete source/PDF snapshot", restore_state)
        if args.fail_phase == "acquisition":
            raise RuntimeError("Injected acquisition failure before public mutations")
        phase("Acquire, normalize and validate canonical release", lambda: command(sys.executable, "scripts/pipeline/update.py",
              *(["--skip-acquire"] if args.offline else []), *(["--reconcile"] if args.reconcile else [])))
        configuration = json.loads((workspace / "config/session.json").read_text())
        report["effectiveSessionEndDate"] = configuration.get("sineDieDate")
        if store:
            phase("Persist complete acquisition before rendering", persist)
        mutation_started = args.deploy
        if store and args.environment == "staging":
            phase("Remove obsolete staging sitemaps", lambda: remove_remote_sitemaps(store.client, args.bucket, args.prefix))
        phase("Upload added/replaced PDFs independently", deploy_documents)
        if args.fail_phase == "build":
            raise RuntimeError("Injected build failure after document upload")
        phase("Build and check standalone Astro", lambda: command(sys.executable, "scripts/pipeline/build_astro.py"))
        reference_dir = os.environ.get("CAPITOL_STAGING_REFERENCE_DIR")
        if reference_dir and args.environment == "staging":
            try:
                target = Path(reference_dir)
                if not target.is_absolute() or any(target.resolve().is_relative_to(ROOT / p)
                                                   for p in ("public", "build", "build-astro", ".deploy-stage", "src")):
                    raise ValueError("Expected an absolute private reference directory")
                command(sys.executable, "-m", "scripts.pipeline.reference", "--config", "config/session.json",
                        "--state", state, "--routes", workspace, "--output", target,
                        "--cache", target / "private-http", "--cached-only" if args.offline else "--refresh")
                report["reference"] = {"status": "succeeded"}
            except Exception as error:
                report["reference"] = {"status": "failed", "error": str(error)}
        version = None
        if versions:
            version = phase("Retain recoverable hosted content", lambda: site_versions.save(versions, workspace,
                            configuration=configuration, source_snapshot=source_snapshot, revision=revision))
        phase("Deploy changed site files", deploy_site)
        if version:
            phase("Record successful hosted version", lambda: site_versions.activate(versions, version["versionId"]))
        report.update(status="succeeded", deployed=args.deploy)
    except BaseException as error:
        report.update(status="failed", error=str(error))
        data_report_path = workspace / ".artifacts/pipeline-report.json"
        acquisition_validated = data_report_path.exists() and any(
            p["name"] == "Validate source acquisition" and p["status"] == "succeeded"
            for p in json.loads(data_report_path.read_text()).get("phases", []))
        if store and source_snapshot is None and acquisition_validated:
            try:
                phase("Preserve complete acquisition after failure", persist)
            except Exception as persistence_error:
                report["sourcePersistenceError"] = str(persistence_error)
        if mutation_started and versions:
            try:
                report["recovery"] = phase("Restore previously hosted version after failure", recover)
            except Exception as recovery_error:
                report["recoveryError"] = str(recovery_error)
        raise
    finally:
        if lock_owner and store:
            try:
                key = args.source_prefix + "/writer-lock.json"
                response = store.client.get_object(Bucket=args.bucket, Key=key)
                if json.loads(response["Body"].read())["owner"] == lock_owner:
                    store.client.delete_object(Bucket=args.bucket, Key=key)
            except Exception as lock_error:
                report.update(status="failed", lockReleaseError=str(lock_error))
        for key, path in {"data": ".artifacts/pipeline-report.json", "documents": ".artifacts/document-deploy-report.json",
                          "build": ".artifacts/astro-build-report.json", "publication": ".artifacts/publication-report.json", "relationships": ".artifacts/relationships/model.report.json", "site": ".artifacts/deploy-report.json",
                          "referenceReview": ".artifacts/bill-parity.json",
                          "electionReview": ".artifacts/election-inputs-report.json",
                          "voteReview": ".artifacts/vote-acquisition-report.json",
                          "cacheReview": ".artifacts/cache-prune-report.json",
                          "inputReview": f"inputs/generated/session-{config.session_id}/session-inputs-report.json"}.items():
            if (workspace / path).is_file():
                report[key] = json.loads((workspace / path).read_text())
        report["sourceSnapshot"] = source_snapshot
        write()
        print(f"Run report: {args.report}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-config", type=Path, default=ROOT / "config/session-2027.json")
    parser.add_argument("--deploy", action="store_true", help="Publish to the explicitly selected environment")
    parser.add_argument("--environment", choices=["staging", "production"], default="staging")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--reconcile", action="store_true")
    parser.add_argument("--rollback", action="store_true", help="Restore the preceding successful hosted version of the selected environment")
    parser.add_argument("--fail-phase", choices=["acquisition", "build", "site-upload"], help="Controlled staging recovery verification")
    parser.add_argument("--seed-state", type=Path)
    parser.add_argument("--seed-documents", type=Path)
    parser.add_argument("--bucket", default=os.environ.get("CAPITOL_S3_BUCKET", "projects.montanafreepress.org"))
    parser.add_argument("--prefix", default=os.environ.get("CAPITOL_DEPLOY_PREFIX"))
    parser.add_argument("--source-prefix")
    parser.add_argument("--distribution", default=os.environ.get("CAPITOL_CLOUDFRONT_DISTRIBUTION_ID", "E1G7ISX2SZFY34"))
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/runner-report.json")
    args = parser.parse_args()
    try:
        result = run(args)
        if result["status"] != "succeeded":
            raise RuntimeError(result.get("lockReleaseError", "Pipeline did not finish successfully"))
    except Exception as error:
        report = json.loads(args.report.read_text()) if args.report.exists() else {}
        if report.get("status") != "failed":
            report.update(status="failed", error=str(error))
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2) + "\n")
        raise


if __name__ == "__main__":
    main()
