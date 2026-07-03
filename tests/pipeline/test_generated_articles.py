from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_articles import build_generated_articles, normalize_articles


class GeneratedArticlesTest(unittest.TestCase):
    def test_normalizes_coverage_article_for_page_data(self) -> None:
        articles = normalize_articles(
            [
                {
                    "title": "Generated article",
                    "date": "2026-06-24T17:51:46",
                    "link": "https://example.com/story",
                    "tags": ["House Bill 664", "Jane Doe", "Greg Gianforte"],
                    "categories": ["Water"],
                    "featuredImage": "https://example.com/image",
                    "author": "Reporter",
                }
            ],
            lawmaker_name_set={"Jane Doe"},
        )

        self.assertEqual(articles[0]["category"], "Water")
        self.assertEqual(articles[0]["date"], "2026-06-24T23:51:46.000Z")
        self.assertEqual(articles[0]["billTags"], ["HB 664"])
        self.assertEqual(articles[0]["lawmakerTags"], ["Jane Doe"])
        self.assertEqual(articles[0]["governorTags"], ["Greg Gianforte"])
        self.assertEqual(articles[0]["imageUrl"], "https://example.com/image")

    def test_build_writes_generated_article_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "articles.json"
            output = root / "generated" / "articles.json"
            source.write_text(
                json.dumps(
                    [
                        {
                            "title": "Generated article",
                            "date": "2026-06-24T17:51:46",
                            "link": "https://example.com/story",
                            "tags": ["House Bill 664"],
                            "categories": ["Water"],
                            "featuredImage": None,
                            "author": None,
                        }
                    ]
                ),
                encoding="utf-8",
            )

            summary = build_generated_articles(source=source, output=output)
            articles = json.loads(output.read_text(encoding="utf-8"))

            self.assertEqual(summary["rawArticles"], 1)
            self.assertEqual(summary["generatedArticles"], 1)
            self.assertEqual(articles[0]["billTags"], ["HB 664"])


if __name__ == "__main__":
    unittest.main()
