from __future__ import annotations

import argparse
import atexit
import asyncio
import aiohttp
import json
import os
import re
import tempfile
import time
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode

from packages.interface.acquire import DEFAULT_STATE
from packages.interface.session import DEFAULT_SESSION_CONFIG, SessionConfig, load_session_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOCUMENTS = ROOT / ".documents"
API_ROOT = "https://api.legmt.gov"
USER_AGENT = "MTFP-Legislative-Scraper/2.0 (+https://montanafreepress.org/contact/)"


class DocumentFolderNotFound(RuntimeError):
    """The state explicitly reports that this document folder is not published."""


@dataclass(frozen=True)
class DocumentType:
    key: str
    endpoint: str
    selection: str
    predicate: Callable[[dict[str, Any]], bool] | None = None


DOCUMENT_TYPES = {
    "bill-texts": DocumentType("bill-texts", "getBillVersions", "latest-version"),
    "amendments": DocumentType("amendments", "getBillAmendments", "all-amendments"),
    "fiscal-notes": DocumentType("fiscal-notes", "getBillFiscalNotes", "latest"),
    "legal-notes": DocumentType(
        "legal-notes",
        "getBillOther",
        "latest",
        lambda document: "Legal Review Note" in document.get("fileName", ""),
    ),
    "veto-letters": DocumentType(
        "veto-letters",
        "getBillOther",
        "all-veto-documents",
        lambda document: "Veto" in document.get("fileName", ""),
    ),
}


def atomic_write(path: Path, contents: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def amendment_base_name(file_name: str) -> str:
    return re.sub(r"\(\d+\)(?=\.[^.]+$)", "", file_name)


def select_documents(
    documents: list[dict[str, Any]],
    document_type: DocumentType,
) -> list[dict[str, Any]]:
    candidates = [
        document
        for document in documents
        if document.get("id") is not None
        and document.get("fileName")
        and (document_type.predicate is None or document_type.predicate(document))
    ]
    if not candidates:
        return []
    if document_type.selection == "latest":
        return [max(candidates, key=lambda document: document["id"])]
    if document_type.selection == "latest-version":
        return [max(candidates, key=lambda document: document["id"])]
    if document_type.selection == "all-veto-documents":
        return sorted(candidates, key=lambda document: document["fileName"])
    if document_type.selection == "all-amendments":
        grouped: dict[str, list[dict[str, Any]]] = {}
        for document in candidates:
            grouped.setdefault(amendment_base_name(document["fileName"]), []).append(document)
        selected = []
        for base_name, versions in grouped.items():
            exact = next(
                (document for document in versions if document["fileName"] == base_name),
                None,
            )
            selected.append(exact or max(versions, key=lambda document: document["id"]))
        return sorted(selected, key=lambda document: document["fileName"])
    raise ValueError(f"unsupported document selection: {document_type.selection}")


def load_bill_list(state_root: Path, session_id: int) -> list[dict[str, Any]]:
    path = state_root / "sessions" / str(session_id) / "bills" / "list.json"
    if not path.exists():
        raise FileNotFoundError(
            f"bill list not found at {path}; run npm run pipeline:acquire:bills first"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def parse_bill_filter(values: list[str]) -> set[str]:
    bills = set()
    for value in values:
        normalized = value.upper().replace(" ", "-")
        if not re.fullmatch(r"[A-Z]{2}-\d+", normalized):
            raise ValueError(f"invalid bill identifier: {value}")
        bills.add(normalized)
    return bills


def parse_types(value: str) -> list[DocumentType]:
    keys = [item.strip() for item in value.split(",") if item.strip()]
    unknown = sorted(set(keys) - DOCUMENT_TYPES.keys())
    if unknown:
        raise ValueError(f"unknown document types: {unknown}")
    return [DOCUMENT_TYPES[key] for key in keys]


def safe_document_filename(value: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."} or any(character in value for character in ("/", "\\", "\0")):
        raise ValueError(f"Unsafe document filename: {value!r}")
    return value


class DocumentAcquirer:
    def __init__(
        self,
        config: SessionConfig,
        documents_root: Path,
        state_root: Path,
        concurrency: int = 10,
    ):
        self.reconcile = os.environ.get("CAPITOL_ACQUISITION_MODE") == "reconcile"
        self.config = config
        self.documents_root = documents_root
        self.state_root = state_root
        self.concurrency = concurrency
        self.semaphore = asyncio.Semaphore(concurrency)
        self.metadata_root = (
            state_root / "sessions" / str(config.session_id) / "documents" / "metadata"
        )
        self.downloaded = 0
        self.unchanged = 0
        self.documents = 0
        self.missing_folders = set()
        self.metadata_cache = {}
        self.session = None
        self.http_metrics = {"requests": 0, "downloadedBytes": 0, "notModified": 0, "staleFallbacks": 0}
        self.metrics_lock = threading.Lock()
        if os.environ.get("CAPITOL_HTTP_METRICS"):
            atexit.register(self.write_http_metrics)

    def write_http_metrics(self):
        with Path(os.environ["CAPITOL_HTTP_METRICS"]).open("a") as output:
            output.write(json.dumps(self.http_metrics) + "\n")

    def request_sync(
        self,
        method: str,
        url: str,
        *,
        response_type: str,
    ) -> Any:
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                request = urllib.request.Request(
                    url,
                    method=method,
                    headers={"User-Agent": USER_AGENT},
                )
                with self.metrics_lock:
                    self.http_metrics["requests"] += 1
                with urllib.request.urlopen(request, timeout=60) as response:
                    contents = response.read()
                with self.metrics_lock:
                    self.http_metrics["downloadedBytes"] += len(contents)
                if response_type == "json":
                    return json.loads(contents)
                if response_type == "text":
                    return contents.decode("utf-8").strip()
                return contents
            except urllib.error.HTTPError as error:
                body = error.read()
                error.close()
                with self.metrics_lock:
                    self.http_metrics["downloadedBytes"] += len(body)
                try:
                    failure = json.loads(body)
                except (ValueError, UnicodeDecodeError):
                    failure = {}
                if (error.code == 404 and response_type == "json" and method == "GET"
                        and "/docs/v1/documents/getBill" in url
                        and isinstance(failure, dict)
                        and failure.get("className") == "gov.legmt.logicaldoc.exception.FolderNotFoundException"):
                    raise DocumentFolderNotFound(failure.get("message", url)) from error
                if error.code < 500:
                    raise
                last_error = error
                if attempt < 3:
                    time.sleep(attempt)
            except (urllib.error.URLError, TimeoutError) as error:
                last_error = error
                if attempt < 3:
                    time.sleep(attempt)
        raise RuntimeError(f"request failed after 3 attempts: {url}: {last_error}")

    async def request(self, method: str, url: str, *, response_type: str) -> Any:
        async with self.semaphore:
            if self.session is None:
                return await asyncio.to_thread(self.request_sync, method, url, response_type=response_type)
            last_error = None
            for attempt in range(1, 4):
                delay = attempt
                try:
                    self.http_metrics["requests"] += 1
                    async with self.session.request(method, url, allow_redirects=True) as response:
                        contents = await response.read()
                        self.http_metrics["downloadedBytes"] += len(contents)
                        if response.status >= 400:
                            try:
                                failure = json.loads(contents)
                            except (ValueError, UnicodeDecodeError):
                                failure = {}
                            if (response.status == 404 and response_type == "json" and method == "GET"
                                    and "/docs/v1/documents/getBill" in url and isinstance(failure, dict)
                                    and failure.get("className") == "gov.legmt.logicaldoc.exception.FolderNotFoundException"):
                                raise DocumentFolderNotFound(failure.get("message", url))
                            last_error = urllib.error.HTTPError(url, response.status, response.reason, response.headers, None)
                            if response.status < 500 and response.status != 429:
                                raise last_error
                            retry_after = response.headers.get("Retry-After", "")
                            if retry_after.isdecimal():
                                delay = max(1, int(retry_after))
                                if delay > 60:
                                    raise RuntimeError("Upstream requested a long rate-limit delay; stopping rather than polling sooner")
                        elif response_type == "json":
                            return json.loads(contents)
                        elif response_type == "text":
                            return contents.decode("utf-8").strip()
                        else:
                            return contents
                except (aiohttp.ClientError, TimeoutError) as error:
                    last_error = error
                if attempt < 3:
                    await asyncio.sleep(delay)
            raise RuntimeError(f"request failed after 3 attempts: {url}: {last_error}")

    async def fetch_metadata(
        self,
        bill: dict[str, Any],
        document_type: DocumentType,
    ) -> list[dict[str, Any]]:
        query = urlencode(
            {
                "legislatureOrdinal": self.config.legislature_ordinal,
                "sessionOrdinal": self.config.session_ordinal,
                "billType": bill["billType"],
                "billNumber": bill["billNumber"],
            }
        )
        cache_key = (bill["billType"], bill["billNumber"], document_type.endpoint)
        if cache_key not in self.metadata_cache:
            try:
                self.metadata_cache[cache_key] = await self.request(
                    "GET", f"{API_ROOT}/docs/v1/documents/{document_type.endpoint}?{query}", response_type="json")
            except DocumentFolderNotFound:
                self.metadata_cache[cache_key] = None
        documents = self.metadata_cache[cache_key]
        if documents is None:
            self.missing_folders.add((bill["billType"], bill["billNumber"], document_type.key))
            return []
        if not isinstance(documents, list):
            raise ValueError(
                f"{document_type.endpoint} returned non-array data for "
                f"{bill['billType']}-{bill['billNumber']}"
            )
        return documents

    async def acquire_type(
        self,
        bill: dict[str, Any],
        document_type: DocumentType,
    ) -> None:
        bill_id = f"{bill['billType']}-{bill['billNumber']}"
        parse_bill_filter([bill_id])
        metadata = await self.fetch_metadata(bill, document_type)
        selected = select_documents(metadata, document_type)
        metadata_path = self.metadata_root / document_type.key / f"{bill_id}.json"
        previous = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else []
        if previous and (bill["billType"], bill["billNumber"], document_type.key) in self.missing_folders:
            raise ValueError(f"Previously published document folder disappeared: {bill_id}/{document_type.key}")
        previous_records = {item["fileName"]: item for item in previous}
        expected_names = {safe_document_filename(document["fileName"]) for document in selected}

        destination = self.documents_root / document_type.key / bill_id
        destination.mkdir(parents=True, exist_ok=True)
        for document in selected:
            target = destination / document["fileName"]
            if not self.reconcile and target.exists() and target.stat().st_size > 0 and previous_records.get(target.name) == document:
                self.unchanged += 1
                self.documents += 1
                continue
            contents = await self.request("GET", f"{API_ROOT}/docs/v1/documents/getContent?documentId={document['id']}", response_type="bytes")
            if not contents.startswith(b"%PDF"):
                raise ValueError(f"downloaded file is not a PDF: {bill_id}/{target.name}")
            atomic_write(target, contents)
            self.downloaded += 1
            self.documents += 1

        # Keep the last working documents and metadata until replacements arrive.
        if document_type.selection in {"latest", "latest-version"}:
            for existing in destination.glob("*.pdf"):
                if existing.name not in expected_names:
                    existing.unlink()
        atomic_write(
            metadata_path,
            json.dumps(selected, ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n",
        )

    async def acquire(
        self,
        bills: list[dict[str, Any]],
        document_types: list[DocumentType],
    ) -> dict[str, int]:
        self.metadata_cache.clear()
        self.missing_folders.clear()
        for document_type in document_types:
            (self.documents_root / document_type.key).mkdir(parents=True, exist_ok=True)

        completed = 0
        total = len(bills)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        for bill in bills:
            queue.put_nowait(bill)

        async def worker() -> None:
            nonlocal completed
            while True:
                try:
                    bill = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                try:
                    for document_type in document_types:
                        await self.acquire_type(bill, document_type)
                    completed += 1
                    if completed % 50 == 0 or completed == total:
                        print(
                            f"Documents: {completed}/{total} bills; "
                            f"{self.downloaded} downloaded, {self.unchanged} unchanged",
                            flush=True,
                        )
                finally:
                    queue.task_done()

        connector = aiohttp.TCPConnector(limit=self.concurrency, limit_per_host=self.concurrency)
        async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=60),
                                        headers={"User-Agent": USER_AGENT}, cookie_jar=aiohttp.DummyCookieJar()) as session:
            self.session = session
            tasks = [asyncio.create_task(worker()) for _ in range(min(self.concurrency, max(total, 1)))]
            try:
                await asyncio.gather(*tasks)
            except BaseException:
                for task in tasks: task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                raise
            finally:
                self.session = None

        return {
            "bills": total,
            "documents": self.documents,
            "downloaded": self.downloaded,
            "unchanged": self.unchanged,
            "unpublishedFolders": len(self.missing_folders),
        }


async def main_async(arguments: argparse.Namespace) -> None:
    config = load_session_config(arguments.session_config)
    bills = load_bill_list(arguments.state, config.session_id)
    bill_filter = parse_bill_filter(arguments.bill)
    if bill_filter:
        bills = [
            bill
            for bill in bills
            if f"{bill['billType']}-{bill['billNumber']}" in bill_filter
        ]
        missing = bill_filter - {
            f"{bill['billType']}-{bill['billNumber']}" for bill in bills
        }
        if missing:
            raise ValueError(f"bills not found in acquired bill list: {sorted(missing)}")
    if arguments.limit:
        bills = bills[: arguments.limit]

    document_types = parse_types(arguments.types)
    acquirer = DocumentAcquirer(
        config,
        arguments.documents,
        arguments.state,
        arguments.concurrency,
    )
    summary = await acquirer.acquire(bills, document_types)
    print(
        f"Document acquisition complete: {summary['documents']} documents, "
        f"{summary['downloaded']} downloaded, {summary['unchanged']} unchanged"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch legislative PDFs into ignored local public directories"
    )
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--documents", type=Path, default=DEFAULT_DOCUMENTS)
    parser.add_argument(
        "--types",
        default="bill-texts,amendments,fiscal-notes,legal-notes,veto-letters",
        help=f"Comma-separated document types: {','.join(DOCUMENT_TYPES)}",
    )
    parser.add_argument(
        "--bill",
        action="append",
        default=[],
        help="Limit acquisition to a bill such as HB-2; may be repeated",
    )
    parser.add_argument("--limit", type=int, help="Limit acquisition to the first N bills")
    parser.add_argument("--concurrency", type=int, default=10)
    arguments = parser.parse_args()
    if arguments.concurrency < 1 or arguments.concurrency > 32:
        parser.error("--concurrency must be between 1 and 32")
    if arguments.limit is not None and arguments.limit < 1:
        parser.error("--limit must be positive")
    asyncio.run(main_async(arguments))


if __name__ == "__main__":
    main()
