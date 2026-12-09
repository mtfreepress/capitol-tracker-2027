from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from packages.data.generated_governor import build_generated_governor, governor_articles


class GeneratedGovernorTest(unittest.TestCase):
    def test_filters_articles_to_current_governor(self) -> None:
        articles = governor_articles(
            [
                {"title": "Governor story", "governorTags": ["Greg Gianforte"]},
                {"title": "Other story", "governorTags": []},
                {"title": "Former governor story", "governorTags": ["Steve Bullock"]},
            ]
        )

        self.assertEqual(articles, [{"title": "Governor story", "governorTags": ["Greg Gianforte"]}])

    def test_build_writes_governor_page_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            text = root / "governor.md"
            articles = root / "articles.json"
            output = root / "governor.json"
            text.write_text("Governor page text\n", encoding="utf-8")
            articles.write_text(
                json.dumps(
                    [
                        {"title": "Governor story", "governorTags": ["Greg Gianforte"]},
                        {"title": "Other story", "governorTags": []},
                    ]
                ),
                encoding="utf-8",
            )

            summary = build_generated_governor(text=text, articles=articles, output=output)
            page = json.loads(output.read_text(encoding="utf-8"))

            self.assertEqual(summary["articles"], 1)
            self.assertEqual(page["text"], "Governor page text")
            self.assertEqual(page["articles"], [{"title": "Governor story", "governorTags": ["Greg Gianforte"]}])


if __name__ == "__main__":
    unittest.main()
