from __future__ import annotations

import unittest

from packages.interface.documents import (
    DOCUMENT_TYPES,
    amendment_base_name,
    parse_bill_filter,
    parse_types,
    select_documents,
)


class DocumentAcquisitionTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
