from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from packages.data.generated_articles import (
    DEFAULT_OUTPUT as DEFAULT_GENERATED_ARTICLES,
    build_generated_articles,
)
from packages.data.generated_bills import DEFAULT_ARTICLES
from packages.data.release import canonical_json
from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEXT = configured_input("governorText", default=ROOT / "inputs/annotations/pages/governor.md")
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "pages" / "governor.json"
DEFAULT_GOVERNOR_NAME = "Greg Gianforte"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def governor_articles(
    articles: list[Any],
    *,
    governor_name: str = DEFAULT_GOVERNOR_NAME,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for article in articles:
        if not isinstance(article, dict):
            continue
        tags = article.get("governorTags") or []
        if isinstance(tags, list) and governor_name in tags:
            selected.append(article)
    return selected


def build_generated_governor(
    *,
    text: Path = DEFAULT_TEXT,
    articles: Path = DEFAULT_GENERATED_ARTICLES,
    output: Path = DEFAULT_OUTPUT,
    governor_name: str = DEFAULT_GOVERNOR_NAME,
) -> dict[str, Any]:
    if not articles.exists():
        build_generated_articles(source=DEFAULT_ARTICLES, output=articles)
    normalized_articles = read_json(articles)
    if not isinstance(normalized_articles, list):
        raise ValueError(f"generated articles must be an array: {articles}")

    page = {
        "text": text.read_text(encoding="utf-8").strip(),
        "articles": governor_articles(
            normalized_articles,
            governor_name=governor_name,
        ),
    }
    write_json(output, page)
    return {
        "output": str(output),
        "articles": len(page["articles"]),
        "governorName": governor_name,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived governor page data")
    parser.add_argument("--text", type=Path, default=DEFAULT_TEXT)
    parser.add_argument("--articles", type=Path, default=DEFAULT_GENERATED_ARTICLES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--governor-name", default=DEFAULT_GOVERNOR_NAME)
    arguments = parser.parse_args()

    summary = build_generated_governor(
        text=arguments.text,
        articles=arguments.articles,
        output=arguments.output,
        governor_name=arguments.governor_name,
    )
    print(
        "Generated governor page data: "
        f"{summary['articles']} articles tagged {summary['governorName']}"
    )
    print(f"Governor page data: {summary['output']}")


if __name__ == "__main__":
    main()
