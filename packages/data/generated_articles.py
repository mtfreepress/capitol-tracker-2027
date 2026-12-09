from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from packages.data.generated_bills import (
    DEFAULT_ARTICLES,
    lawmaker_names,
    normalize_article,
)
from packages.data.release import canonical_json
from packages.data.vote_builder import roster_lookup

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "pages" / "articles.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def normalize_articles(
    articles: list[Any],
    *,
    lawmaker_name_set: set[str],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for raw_article in articles:
        if not isinstance(raw_article, dict):
            continue
        article = normalize_article(raw_article, lawmaker_name_set=lawmaker_name_set)
        if article.get("title") and article.get("link"):
            normalized.append(article)
    return normalized


def build_generated_articles(
    *,
    source: Path = DEFAULT_ARTICLES,
    output: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    raw_articles = read_json(source) if source.exists() else []
    if not isinstance(raw_articles, list):
        raise ValueError(f"coverage articles must be an array: {source}")

    articles = normalize_articles(
        raw_articles,
        lawmaker_name_set=lawmaker_names(roster_lookup()),
    )
    write_json(output, articles)
    return {
        "source": str(source),
        "output": str(output),
        "rawArticles": len(raw_articles),
        "generatedArticles": len(articles),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived MTFP article page data")
    parser.add_argument("--source", type=Path, default=DEFAULT_ARTICLES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    summary = build_generated_articles(source=arguments.source, output=arguments.output)
    print(
        "Generated article page data: "
        f"{summary['generatedArticles']}/{summary['rawArticles']} articles"
    )
    print(f"Article page data: {summary['output']}")


if __name__ == "__main__":
    main()
