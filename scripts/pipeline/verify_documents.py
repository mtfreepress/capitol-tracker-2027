"""Exercise changed-document publication in a disposable staging-only prefix."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def verify(workspace, report_path):
    import boto3
    client = boto3.client("s3", region_name="us-west-2")
    bucket = "projects.montanafreepress.org"
    prefix = "capitol-tracker-2027-next/_verification/documents-" + uuid.uuid4().hex
    originals = list((workspace / ".documents/bill-texts").rglob("*.pdf"))
    first = originals[0].read_bytes()
    second = next(path.read_bytes() for path in originals if path.read_bytes() != first)
    report = {"prefix": prefix, "checks": [], "status": "running"}
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); archive = root / "documents"; public = root / "public"
            folder = archive / "bill-texts"; folder.mkdir(parents=True); public.mkdir()
            target = folder / "verification.pdf"
            target.write_bytes(first)
            def deploy(label, changed):
                path = root / "report.json"
                subprocess.run([sys.executable, str(ROOT / "scripts/pipeline/deploy_documents.py"), "--bucket", bucket,
                    "--prefix", prefix, "--documents", str(archive), "--public", str(public), "--retain-removed",
                    "--report", str(path)], check=True, env={**os.environ, "CAPITOL_SDK_UPLOADS": "1"})
                result = json.loads(path.read_text())
                if result["changedFiles"] != changed or result["deletedFiles"] != 0:
                    raise ValueError(f"Unexpected document delta for {label}: {result}")
                report["checks"].append({"name": label, **result})
            deploy("initial PDF", 1)
            deploy("unchanged repeat", 0)
            target.write_bytes(second)
            deploy("replacement at unchanged filename", 1)
            actual = client.get_object(Bucket=bucket, Key=prefix + "/bill-texts/verification.pdf")["Body"].read()
            if hashlib.sha256(actual).digest() != hashlib.sha256(second).digest():
                raise ValueError("Replacement bytes differ from selected source PDF")
            added = folder / "added.pdf"; added.write_bytes(first)
            deploy("additional PDF", 1)
            added.unlink()
            deploy("retain removed PDF for existing references", 0)
            client.head_object(Bucket=bucket, Key=prefix + "/bill-texts/added.pdf")
        report["status"] = "succeeded"
    except BaseException as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        keys = []
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix + "/"):
            keys.extend({"Key": item["Key"]} for item in page.get("Contents", []))
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
        report["temporaryObjectsRemoved"] = len(keys)
        report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=ROOT / ".artifacts/document-delta-verification.json")
    args = parser.parse_args()
    print(json.dumps(verify(args.workspace, args.report), indent=2))
