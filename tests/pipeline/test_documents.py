from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from packages.interface.documents import (
    DOCUMENT_TYPES,
    DocumentAcquirer,
    amendment_base_name,
    parse_bill_filter,
    parse_types,
    select_documents,
    safe_document_filename,
)
from packages.interface.session import load_session_config


class DocumentAcquisitionTest(unittest.TestCase):
    def test_rejects_source_filenames_with_path_traversal(self):
        for name in ("../outside.pdf", "/outside.pdf", "nested/file.pdf", "..\\outside.pdf", "bad\0.pdf"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_document_filename(name)

    def test_selects_latest_single_document(self) -> None:
        documents = [
            {"id": 1, "fileName": "old.pdf"},
            {"id": 2, "fileName": "new.pdf"},
        ]
        self.assertEqual(
            select_documents(documents, DOCUMENT_TYPES["fiscal-notes"]),
            [{"id": 2, "fileName": "new.pdf"}],
        )

    def test_filters_legal_notes_and_veto_letters(self) -> None:
        documents = [
            {"id": 1, "fileName": "Legal Review Note.pdf"},
            {"id": 2, "fileName": "Governor Veto Letter.pdf"},
            {"id": 3, "fileName": "HB-2-Veto-Poll.pdf"},
        ]
        self.assertEqual(
            select_documents(documents, DOCUMENT_TYPES["legal-notes"])[0]["id"],
            1,
        )
        self.assertEqual(
            [document["id"] for document in select_documents(documents, DOCUMENT_TYPES["veto-letters"])],
            [2, 3],
        )

    def test_deduplicates_numbered_amendment_filenames(self) -> None:
        documents = [
            {"id": 1, "fileName": "HB0002.001.pdf"},
            {"id": 2, "fileName": "HB0002.001(1).pdf"},
        ]
        self.assertEqual(amendment_base_name("HB0002.001(1).pdf"), "HB0002.001.pdf")
        self.assertEqual(
            select_documents(documents, DOCUMENT_TYPES["amendments"]),
            [{"id": 1, "fileName": "HB0002.001.pdf"}],
        )

    def test_parses_filters(self) -> None:
        self.assertEqual(parse_bill_filter(["hb 2", "SB-4"]), {"HB-2", "SB-4"})
        self.assertEqual(
            [item.key for item in parse_types("amendments,legal-notes")],
            ["amendments", "legal-notes"],
        )


class DocumentRefreshTest(unittest.IsolatedAsyncioTestCase):
    async def test_metadata_requests_reuse_a_connection_and_close_the_pool(self):
        from aiohttp import web
        connections = set()
        async def metadata(request):
            connections.add(id(request.transport))
            return web.json_response([])
        app = web.Application(); app.router.add_get('/docs/v1/documents/{kind}', metadata)
        runner = web.AppRunner(app); await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0); await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                acquirer = DocumentAcquirer(load_session_config(), root / 'docs', root / 'state', concurrency=1)
                with patch('packages.interface.documents.API_ROOT', f'http://127.0.0.1:{port}'):
                    await acquirer.acquire([{'billType': 'HB', 'billNumber': 1}], [DOCUMENT_TYPES['bill-texts'], DOCUMENT_TYPES['fiscal-notes']])
                self.assertEqual(acquirer.http_metrics['requests'], 2)
                self.assertEqual(len(connections), 1)
                self.assertIsNone(acquirer.session)
        finally:
            await runner.cleanup()

    async def test_pooled_missing_folder_preserves_previously_published_veto(self):
        from aiohttp import web
        async def missing(request):
            return web.json_response({'className': 'gov.legmt.logicaldoc.exception.FolderNotFoundException', 'message': 'No Folder found'}, status=404)
        app = web.Application(); app.router.add_get('/docs/v1/documents/getBillOther', missing)
        runner = web.AppRunner(app); await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0); await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory); acquirer = DocumentAcquirer(load_session_config(), root / 'docs', root / 'state')
                metadata = acquirer.metadata_root / 'veto-letters/HB-1.json'
                metadata.parent.mkdir(parents=True); metadata.write_text('[{"id":1,"fileName":"Veto.pdf"}]')
                pdf = root / 'docs/veto-letters/HB-1/Veto.pdf'; pdf.parent.mkdir(parents=True); pdf.write_bytes(b'%PDF-old')
                with patch('packages.interface.documents.API_ROOT', f'http://127.0.0.1:{port}'):
                    with self.assertRaisesRegex(ValueError, 'disappeared'):
                        await acquirer.acquire([{'billType': 'HB', 'billNumber': 1}], [DOCUMENT_TYPES['legal-notes'], DOCUMENT_TYPES['veto-letters']])
                self.assertEqual(acquirer.http_metrics['requests'], 1)
                self.assertEqual(pdf.read_bytes(), b'%PDF-old')
                self.assertEqual(json.loads(metadata.read_text())[0]['id'], 1)
                self.assertIsNone(acquirer.session)
        finally:
            await runner.cleanup()

    async def test_other_metadata_is_shared_but_filtered_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            acquirer = DocumentAcquirer(load_session_config(), root / "docs", root / "state")
            source = [{"id": 1, "fileName": "Legal Review Note.pdf"}, {"id": 2, "fileName": "Governor Veto Letter.pdf"}]
            acquirer.request = AsyncMock(return_value=source)
            bill = {"billType": "HB", "billNumber": 1}
            legal = await acquirer.fetch_metadata(bill, DOCUMENT_TYPES["legal-notes"])
            veto = await acquirer.fetch_metadata(bill, DOCUMENT_TYPES["veto-letters"])
            self.assertEqual(select_documents(legal, DOCUMENT_TYPES["legal-notes"])[0]['id'], 1)
            self.assertEqual(select_documents(veto, DOCUMENT_TYPES["veto-letters"])[0]['id'], 2)
            acquirer.request.assert_awaited_once()

    async def test_metadata_revision_refreshes_same_id_via_direct_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            acquirer = DocumentAcquirer(load_session_config(), root / "docs", root / "state")
            metadata = acquirer.metadata_root / "bill-texts/HB-1.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps([{"id": 1, "fileName": "bill.pdf", "date": "old"}]))
            pdf = root / "docs/bill-texts/HB-1/bill.pdf"
            pdf.parent.mkdir(parents=True); pdf.write_bytes(b"%PDF-old")
            acquirer.fetch_metadata = AsyncMock(return_value=[{"id": 1, "fileName": "bill.pdf", "date": "new"}])
            acquirer.request = AsyncMock(return_value=b"%PDF-new")
            await acquirer.acquire_type({"billType": "HB", "billNumber": 1}, DOCUMENT_TYPES["bill-texts"])
            self.assertIn('/getContent?documentId=1', acquirer.request.call_args.args[1])
            self.assertEqual(pdf.read_bytes(), b"%PDF-new")

    async def test_failed_refresh_keeps_last_working_pdf_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            acquirer = DocumentAcquirer(load_session_config(), root / "docs", root / "state")
            metadata = acquirer.metadata_root / "bill-texts/HB-1.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps([{"id": 1, "fileName": "old.pdf"}]))
            pdf = root / "docs/bill-texts/HB-1/old.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-old")
            acquirer.fetch_metadata = AsyncMock(return_value=[{"id": 2, "fileName": "new.pdf"}])
            acquirer.request = AsyncMock(side_effect=RuntimeError("offline"))
            with self.assertRaises(RuntimeError):
                await acquirer.acquire_type({"billType": "HB", "billNumber": 1}, DOCUMENT_TYPES["bill-texts"])
            self.assertEqual(pdf.read_bytes(), b"%PDF-old")
            self.assertEqual(json.loads(metadata.read_text())[0]["id"], 1)

    async def test_reconciliation_refreshes_unchanged_id_and_preserves_pdf_on_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict("os.environ", {"CAPITOL_ACQUISITION_MODE": "reconcile"}):
                acquirer = DocumentAcquirer(load_session_config(), root / "docs", root / "state")
            metadata = acquirer.metadata_root / "bill-texts/HB-1.json"
            metadata.parent.mkdir(parents=True)
            original = json.dumps([{"id": 1, "fileName": "bill.pdf"}])
            metadata.write_text(original)
            pdf = root / "docs/bill-texts/HB-1/bill.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-old")
            acquirer.fetch_metadata = AsyncMock(return_value=json.loads(original))
            acquirer.request = AsyncMock(return_value=b"%PDF-new")
            bill = {"billType": "HB", "billNumber": 1}
            await acquirer.acquire_type(bill, DOCUMENT_TYPES["bill-texts"])
            self.assertEqual(pdf.read_bytes(), b"%PDF-new")
            self.assertEqual(acquirer.unchanged, 0)
            acquirer.request = AsyncMock(return_value=b"invalid")
            with self.assertRaises(ValueError):
                await acquirer.acquire_type(bill, DOCUMENT_TYPES["bill-texts"])
            self.assertEqual(pdf.read_bytes(), b"%PDF-new")
            self.assertEqual(json.loads(metadata.read_text()), json.loads(original))

    async def test_new_source_id_refreshes_pdf_with_same_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            acquirer = DocumentAcquirer(load_session_config(), root / "docs", root / "state")
            metadata = acquirer.metadata_root / "bill-texts/HB-1.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps([{"id": 1, "fileName": "bill.pdf"}]))
            pdf = root / "docs/bill-texts/HB-1/bill.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-old")
            acquirer.fetch_metadata = AsyncMock(return_value=[{"id": 2, "fileName": "bill.pdf"}])
            acquirer.request = AsyncMock(return_value=b"%PDF-new")
            bill = {"billType": "HB", "billNumber": 1}
            await acquirer.acquire_type(bill, DOCUMENT_TYPES["bill-texts"])
            self.assertEqual(pdf.read_bytes(), b"%PDF-new")
            self.assertEqual(json.loads(metadata.read_text())[0]["id"], 2)
            await acquirer.acquire_type(bill, DOCUMENT_TYPES["bill-texts"])
            acquirer.request.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
