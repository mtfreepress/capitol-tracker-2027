from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from packages.data.generated_static_pages import (
    build_bill_categories,
    build_process_annotations,
    page_text,
)


class GeneratedStaticPagesTest(unittest.TestCase):
    def test_reads_markdown_page_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.md"
            path.write_text("Hello\n\nWorld", encoding="utf-8")

            self.assertEqual(page_text(path), {"text": "Hello\n\nWorld"})

    def test_builds_bill_categories_from_old_or_new_annotation_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "hb-1.yml").write_text(
                "\n".join(
                    [
                        "---",
                        "identifier: HB 1",
                        "billCategory: Budget",
                        "categoryDescription: Budget bills",
                        "categoryOrder: 2",
                        "showCategory: true",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "hb-2.yml").write_text(
                "\n".join(
                    [
                        "---",
                        "identifier: HB 2",
                        "category: Taxes",
                    ]
                ),
                encoding="utf-8",
            )

            self.assertEqual(
                build_bill_categories(root),
                [
                    {
                        "category": "Budget",
                        "description": "Budget bills",
                        "order": 2,
                        "show": True,
                    },
                    {
                        "category": "Taxes",
                        "description": None,
                        "order": None,
                        "show": False,
                    },
                ],
            )

    def test_builds_process_annotations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "process-notes.yml"
            path.write_text(
                "\n".join(
                    [
                        "---",
                        "- key: howBillsMove",
                        "  content: |",
                        "    Bills move.\n",
                    ]
                ),
                encoding="utf-8",
            )

            self.assertEqual(
                build_process_annotations(path),
                [{"key": "howBillsMove", "content": "Bills move.\n"}],
            )


if __name__ == "__main__":
    unittest.main()
