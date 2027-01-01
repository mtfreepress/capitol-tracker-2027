"""Prepare environment-specific crawler files in the actual static export."""
import re
from pathlib import Path
from xml.sax.saxutils import escape


def indexable(relative: Path) -> bool:
    return relative != Path('calendar/index.html') and relative.name == 'index.html' and relative.parts[0] not in {
        'bill-cards', 'lawmaker-cards', '404', '_not-found', 'compat-errors',
    }


def prepare(output: Path, base_path: str, *, production: bool = False, allow_indexing: bool = False):
    indexing = production and allow_indexing is True
    removed = []
    for path in output.rglob("*"):
        if path.is_file() and path.name.lower().startswith("sitemap") and path.suffix.lower() in {".xml", ".gz", ".txt"}:
            removed.append(str(path.relative_to(output)))
            path.unlink()
    count = 0
    for path in output.rglob("*.html"):
        original = path.read_text()
        html = re.sub(r'<meta\s+[^>]*name=["\']robots["\'][^>]*>', '', original, flags=re.I)
        if not indexing:
            html = re.sub(r"<head([^>]*)>", r'<head\1><meta name="robots" content="noindex, nofollow">', html, count=1, flags=re.I)
            count += 1
        elif not indexable(path.relative_to(output)):
            html = re.sub(r"<head([^>]*)>", r'<head\1><meta name="robots" content="noindex, follow">', html, count=1, flags=re.I)
            count += 1
        if html != original:
            path.write_text(html)
    origin = "https://projects.montanafreepress.org"
    if indexing:
        urls = []
        for path in sorted(output.rglob("index.html")):
            if not indexable(path.relative_to(output)):
                continue
            route = path.parent.relative_to(output).as_posix()
            urls.append(origin + base_path + "/" + (route + "/" if route != "." else ""))
        (output / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{escape(url)}</loc></url>' for url in urls) + '</urlset>\n')
        robots = f"User-agent: *\nAllow: /\nSitemap: {origin}{base_path}/sitemap.xml\n"
    else:
        robots = "User-agent: *\nDisallow: /\n"
    (output / "robots.txt").write_text(robots)
    return {"noindexPages": count, "removedSitemaps": removed, "production": production,
            "indexing": indexing, "sitemapUrls": len(urls) if indexing else 0}


def remove_remote_sitemaps(client, bucket, prefix):
    if prefix != "capitol-tracker-2027-next":
        raise ValueError("Only the reviewed staging prefix is supported")
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix + "/sitemap"):
        keys.extend(item["Key"] for item in page.get("Contents", [])
                    if Path(item["Key"]).suffix.lower() in {".xml", ".gz", ".txt"})
    for start in range(0, len(keys), 1000):
        client.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": key} for key in keys[start:start + 1000]], "Quiet": True})
    return {"removedStagingSitemaps": keys}
