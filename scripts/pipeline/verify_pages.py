"""Offline checks of rendered URLs and renderer-independent page snapshots."""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "https://projects.montanafreepress.org"
DOCUMENT_TYPES = {"bill-texts", "amendments", "fiscal-notes", "legal-notes", "veto-letters"}
REPRESENTATIVE_ROUTES = [
    "/", "/all-bills/", "/house/", "/senate/", "/governor/", "/participation/",
    "/bills/hb-2/", "/bills/hb-76/", "/bills/sb-437/",
    "/lawmakers/Chris-Pope/", "/lawmakers/Alanah-Griffith/",
    "/committees/house-appropriations/", "/committees/joint-appropriations-section-a/",
    "/calendar/04-30-2025/", "/reports/bills-with-legal-notes/", "/reports/mtfp-articles/",
]


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.references = set()
        self.ids = set()
        self.title = []
        self.text = []
        self.headings = []
        self.images = []
        self.links = set()
        self.canonical = None
        self._hidden = 0
        self._main = 0
        self._title = False
        self._heading = None
        self._jsonld = None
        self.structured_data = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and "canonical" in attrs.get("rel", "").split():
            self.canonical = attrs.get("href")
        if tag in {"script", "style"}:
            self._hidden += 1
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._jsonld = []
        if tag == "main":
            self._main += 1
        if tag == "title":
            self._title = True
        if tag in {"h1", "h2", "h3"}:
            self._heading = []
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.ids.add(attrs["name"])
        for attribute in ("href", "src", "poster", "data-bills-url", "data-lookup-url"):
            if attrs.get(attribute):
                self.references.add(attrs[attribute])
        # Local/HTTP srcset URLs do not contain commas. Data URLs are inline assets.
        if attrs.get("srcset") and not attrs["srcset"].lstrip().startswith("data:"):
            self.references.update(item.strip().split()[0] for item in attrs["srcset"].split(",") if item.strip())
        if tag == "meta" and (attrs.get("property") in {"og:image", "og:url"} or attrs.get("name") in {"image", "twitter:image"}):
            if attrs.get("content"):
                self.references.add(attrs["content"])
        if tag == "img" and self._main:
            self.images.append({"src": attrs.get("src", ""), "alt": attrs.get("alt", "")})
        if tag == "a" and self._main and attrs.get("href"):
            self.links.add(attrs["href"])

    def handle_endtag(self, tag):
        if tag == "script" and self._jsonld is not None:
            self.structured_data.append("".join(self._jsonld))
            self._jsonld = None
        if tag in {"script", "style"}:
            self._hidden = max(0, self._hidden - 1)
        if tag == "main":
            self._main = max(0, self._main - 1)
        if tag == "title":
            self._title = False
        if tag in {"h1", "h2", "h3"} and self._heading is not None:
            self.headings.append(" ".join("".join(self._heading).split()))
            self._heading = None

    def handle_data(self, data):
        if self._jsonld is not None:
            self._jsonld.append(data)
        if self._hidden:
            return
        if self._title:
            self.title.append(data)
        if self._main:
            self.text.append(data)
        if self._heading is not None:
            self._heading.append(data)


def route_for(path: Path, build: Path) -> str:
    relative = path.relative_to(build).as_posix()
    if relative == "index.html":
        return "/"
    if relative.endswith("/index.html"):
        return "/" + relative.removesuffix("index.html")
    return "/" + relative


def release_document_index(workspace: Path) -> Path | None:
    pointer = workspace / '.artifacts/current.json'
    if not pointer.exists():
        return None
    release_id = json.loads(pointer.read_text())['releaseId']
    if not re.fullmatch(r'[a-f0-9]{16}', release_id):
        raise ValueError('Invalid current release ID')
    index = workspace / '.artifacts/releases' / release_id / 'data/documents/index.json'
    if not index.is_file():
        raise ValueError('Current release is missing its document index')
    return index


def check_pages(workspace: Path, base_path: str, document_index: Path | None = None) -> tuple[dict, dict]:
    build = workspace / "build"
    files = {p.relative_to(build).as_posix() for p in build.rglob("*") if p.is_file()}
    documents = workspace / ".documents"
    archived = {p.relative_to(documents).as_posix() for p in documents.rglob("*.pdf") if p.is_file()}
    references = defaultdict(set)
    relative_urls = set()
    ids = {}
    pages = {}
    metadata_errors = []
    for path in sorted(build.rglob("*.html")):
        page = Page()
        page.feed(path.read_text(encoding="utf-8"))
        route = base_path + route_for(path, build)
        ids[path.relative_to(build).as_posix()] = page.ids
        pages[route_for(path, build)] = page
        if page.canonical and urljoin(ORIGIN + route, page.canonical).rstrip("/") != (ORIGIN + route).rstrip("/"):
            metadata_errors.append({"reason": "canonical URL does not match rendered route", "url": page.canonical, "sources": [route]})
        for metadata in page.structured_data:
            try:
                json.loads(metadata)
            except ValueError:
                metadata_errors.append({"reason": "invalid JSON-LD", "sources": [route]})
        for reference in page.references:
            resolved = urljoin(ORIGIN + route, reference)
            references[resolved].add(route)
            if not urlsplit(reference).scheme and not urlsplit(reference).netloc:
                relative_urls.add(resolved)
    # The document deployment owns these files; prebuild intentionally excludes
    # them from the site export. Still check every PDF in the canonical index.
    index = document_index or release_document_index(workspace) or build / "document-index.json"
    if index.exists():
        for by_bill in json.loads(index.read_text()).values():
            for rows in by_bill.values():
                for row in rows:
                    references[urljoin(ORIGIN + base_path + "/", row["url"])].add("document-index.json")

    errors = metadata_errors
    if "index.html" not in files:
        errors.append({"reason": "build is missing index.html"})
    checked = 0
    external = 0
    for url, sources in sorted(references.items()):
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or parsed.netloc != urlsplit(ORIGIN).netloc:
            external += 1
            continue
        pathname = unquote(parsed.path)
        # Absolute links to other MTFP projects are outside this local export.
        if base_path and pathname != base_path and not pathname.startswith(base_path + "/"):
            if url in relative_urls:
                errors.append({"url": url, "reason": "link escapes configured base path", "sources": sorted(sources)[:5], "sourceCount": len(sources)})
            external += 1
            continue
        relative = pathname[len(base_path):].lstrip("/")
        checked += 1
        if relative in {'document-index.json', 'bills-with-amendments.txt'} and index.exists():
            continue
        candidates = [relative, relative.rstrip("/") + "/index.html" if relative else "index.html"]
        target = next((item for item in candidates if item in files), None)
        if relative.split("/")[0] in DOCUMENT_TYPES and relative in archived:
            continue
        reason = None
        if target is None:
            reason = "missing target"
        elif parsed.fragment and target in ids and unquote(parsed.fragment) not in ids[target]:
            reason = "missing fragment"
        if reason:
            errors.append({"url": url, "reason": reason, "sources": sorted(sources)[:5], "sourceCount": len(sources)})
    return {"pages": len(pages), "checkedUrls": checked, "externalUrlsSkipped": external, "errors": errors}, pages


def snapshot(pages: dict, base_path: str, release_id: str, routes=REPRESENTATIVE_ROUTES) -> dict:
    def normalize_url(url):
        # A local prefix change should not invalidate semantic page parity.
        if url.startswith(ORIGIN + base_path + "/"):
            return "{site}" + url[len(ORIGIN + base_path):]
        if base_path and url.startswith(base_path + "/"):
            return "{site}" + url[len(base_path):]
        if not base_path and url.startswith("/") and not url.startswith("//"):
            return "{site}" + url
        return url

    snapshots = {}
    for route in routes:
        if route not in pages:
            raise ValueError(f"Representative route is missing: {route}")
        page = pages[route]
        snapshots[route] = {
            "title": " ".join("".join(page.title).split()),
            "canonical": normalize_url(page.canonical) if page.canonical else None,
            "headings": page.headings,
            "mainText": " ".join("".join(page.text).split()),
            "links": sorted({normalize_url(url) for url in page.links}),
            "images": [{**item, "src": normalize_url(item["src"])} for item in page.images],
        }
    return {"schemaVersion": 1, "releaseId": release_id, "routes": sorted(pages), "pages": snapshots}


def compare_snapshot(actual: dict, expected: dict) -> list[str]:
    if actual["releaseId"] != expected["releaseId"]:
        return ["Snapshot release differs from current data; capture and review a new baseline after intentional data changes"]
    errors = []
    if actual["routes"] != expected["routes"]:
        errors.append("Rendered route inventory changed")
    for route, page in expected["pages"].items():
        for field, value in page.items():
            if actual["pages"].get(route, {}).get(field) != value:
                errors.append(f"{route}: {field} changed")
    return errors


def configured_base_path(workspace: Path) -> str:
    session = json.loads((workspace / "config/session.json").read_text())
    return os.environ.get("CAPITOL_BASE_PATH", os.environ.get("BASE_PATH", session["siteBasePath"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=ROOT)
    parser.add_argument("--capture", type=Path, help="Write an explicit baseline for review")
    parser.add_argument("--parity", type=Path, help="Compare a reviewed baseline for the same data release")
    args = parser.parse_args()
    base_path = configured_base_path(args.workspace)
    report, pages = check_pages(args.workspace, base_path)
    if args.capture or args.parity:
        release_id = json.loads((args.workspace / ".artifacts/current.json").read_text())["releaseId"]
        build_report = json.loads((args.workspace / ".artifacts/build-report.json").read_text())
        if build_report.get("status") != "succeeded" or build_report.get("releaseId") != release_id:
            raise ValueError("Run build:measured for the current release before capturing or comparing page snapshots")
        actual = snapshot(pages, base_path, release_id)
        if args.capture:
            if report["errors"]:
                raise ValueError("Fix link errors before capturing a reviewed baseline")
            args.capture.parent.mkdir(parents=True, exist_ok=True)
            args.capture.write_text(json.dumps(actual, indent=2) + "\n")
        if args.parity:
            report["parityErrors"] = compare_snapshot(actual, json.loads(args.parity.read_text()))
    target = args.workspace / ".artifacts/page-check-report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Checked {report['pages']} HTML routes and {report['checkedUrls']} local URLs; {len(report['errors'])} errors. Report: {target}")
    if args.parity:
        print(f"Page snapshot comparison: {len(report['parityErrors'])} differences")
    raise SystemExit(bool(report["errors"] or report.get("parityErrors")))


if __name__ == "__main__":
    main()
