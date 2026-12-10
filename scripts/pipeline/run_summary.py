"""Render the unified runner report for GitHub job summaries."""
import json
from pathlib import Path


def summary(report):
    lines = [f"Pipeline: **{report.get('status', 'no report')}**", "",
             f"Environment: {report.get('environment', 'unknown')}; session: {report.get('sessionId', 'unknown')}; deployed: {report.get('deployed', False)}; duration: {report.get('seconds', 0):.1f}s", "",
             "| Phase | Result | Seconds |", "| --- | --- | ---: |"]
    for phase in report.get("phases", []):
        lines.append(f"| {phase['name']} | {phase['status']} | {phase.get('seconds', 0):.1f} |")
    if report.get("deployed"):
        heading = "Uploaded"
    elif report.get("deployRequested") is False:
        heading = "Planned uploads (no AWS writes)"
    elif report.get("deployRequested"):
        heading = "Upload attempts (see phase status)"
    else:
        heading = "Upload plan/results (see phase status)"
    lines += ["", f"| {heading} | Changed files | Bytes |", "| --- | ---: | ---: |"]
    for label, key in [("PDFs/indexes", "documents"), ("Site/data", "site")]:
        part = report.get(key, {})
        lines.append(f"| {label} | {part.get('changedFiles', 0)} | {part.get('changedBytes', 0)} |")
    for phase in report.get("phases", []):
        part = phase.get("result", {})
        if "uploadBytes" in part:
            lines.append(f"| {phase['name']} | {part.get('uploadObjects', 0)} | {part['uploadBytes']} |")
    http = report.get("data", {}).get("sourceHttp", {})
    if http:
        lines += ["", f"Source HTTP: {http.get('requests', 0)} requests; {http.get('downloadedBytes', 0)} payload bytes; {http.get('notModified', 0)} not modified; {http.get('staleFallbacks', 0)} stale fallbacks."]
    if report.get("voteReview", {}).get("mode") == "bulk":
        lines += [f"Bulk vote/action/hearing reads: {report['voteReview'].get('sourceRequests', 0)} requests."]
    if report.get("cacheReview"):
        part = report["cacheReview"]
        lines += [f"Superseded working-cache blobs removed: {part.get('removedObjects', 0)} objects, {part.get('removedBytes', 0)} bytes (remote history retained)."]
    metadata = report.get("build", {}).get("metadataChecks", {})
    if metadata:
        lines += ["", f"Publication metadata: {metadata.get('status')}; {metadata.get('contentPages', 0)} content pages; {metadata.get('sitemapUrls', 0)} sitemap URLs; {len(metadata.get('errors', []))} errors."]
    review = report.get("inputReview", {})
    if review:
        lines += [f"Source review: {len(review.get('leadershipConflicts', []))} leadership conflicts; {len(review.get('committeeTypesNeedingEditorialClassification', []))} committees need editorial classification."]
    if report.get("error"):
        lines += ["", "Failure: " + report["error"]]
    if "recovery" in report or "recoveryError" in report:
        lines += ["", "Recovery: " + json.dumps(report.get("recovery", report.get("recoveryError")))]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[2] / ".artifacts/runner-report.json"
    print(summary(json.loads(path.read_text()) if path.exists() else {}))
