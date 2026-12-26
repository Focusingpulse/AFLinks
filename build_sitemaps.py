#!/usr/bin/env python3
"""
build_sitemaps.py — Standards-compliant Sitemap Index splitter for AFLinks.

Fixes the 121,150-URL flat sitemap.xml (which exceeded the 50,000-URL Sitemaps.org
and Googlebot hard cap) by emitting:
  - sitemap.xml                     (<sitemapindex> pointing to all child sitemaps)
  - sitemaps/sitemap-core.xml       (20 canonical hub pages + labs + agent manifests)
  - sitemaps/sitemap-pages-1..N.xml (all /pages/*.html chunked strictly <= 45,000 URLs)

Preserves 100% of existing document page URLs while ensuring every single XML file
is strictly valid under Sitemaps.org 0.9 limits (<= 50,000 URLs and <= 50 MB).

Usage:
  python3 build_sitemaps.py
"""

import datetime as dt
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
BASE_URL = "https://focusingpulse.github.io/AFLinks"
SITEMAPS_DIR = ROOT / "sitemaps"
CHUNK_SIZE = 45000
LOC_RE = re.compile(r"<loc>([^<]+)</loc>")


def write_urlset(path: Path, urls: list[tuple[str, str | None, str | None]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod, prio in urls:
        parts = [f"<loc>{escape(loc)}</loc>"]
        if lastmod:
            parts.append(f"<lastmod>{lastmod}</lastmod>")
        if prio:
            parts.append(f"<priority>{prio}</priority>")
        lines.append("  <url>" + "".join(parts) + "</url>")
    lines.append("</urlset>\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    SITEMAPS_DIR.mkdir(exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    # 1. Core hub pages from schema/page-node-map.json + labs
    pmap = json.loads((ROOT / "schema" / "page-node-map.json").read_text(encoding="utf-8"))
    core_urls = []
    core_set = set()
    for p in pmap["pages"]:
        u = p["canonical"]
        prio = "1.0" if p["file"] == "index.html" else ("0.9" if p["file"] in ("library.html", "graph.html", "vault.html", "synthesis.html", "lens.html") else "0.8")
        core_urls.append((u, today, prio))
        core_set.add(u)
    labs_url = f"{BASE_URL}/labs/labs.html"
    if (ROOT / "labs" / "labs.html").is_file() and labs_url not in core_set:
        core_urls.append((labs_url, today, "0.8"))
        core_set.add(labs_url)

    core_path = SITEMAPS_DIR / "sitemap-core.xml"
    write_urlset(core_path, core_urls)

    # 2. Collect all /pages/*.html URLs from disk (authoritative) + any extras from old sitemap
    page_urls = []
    pages_dir = ROOT / "pages"
    if pages_dir.is_dir():
        for f in sorted(pages_dir.glob("*.html")):
            page_urls.append(f"{BASE_URL}/pages/{f.name}")

    # Fallback: if old flat sitemap.xml had additional /pages/ entries, merge union
    old_sm = ROOT / "sitemap.xml"
    if old_sm.is_file():
        old_text = old_sm.read_text(encoding="utf-8", errors="replace")
        if "<urlset" in old_text:
            seen = set(page_urls) | core_set
            for m in LOC_RE.finditer(old_text):
                u = m.group(1).strip()
                if u not in seen and u.startswith(BASE_URL + "/"):
                    seen.add(u)
                    page_urls.append(u)

    # Remove stale chunk files before writing fresh ones
    for old_chunk in SITEMAPS_DIR.glob("sitemap-pages-*.xml"):
        old_chunk.unlink()

    child_sitemaps = [f"{BASE_URL}/sitemaps/sitemap-core.xml"]
    for idx in range(0, len(page_urls), CHUNK_SIZE):
        part_num = (idx // CHUNK_SIZE) + 1
        chunk = page_urls[idx : idx + CHUNK_SIZE]
        chunk_path = SITEMAPS_DIR / f"sitemap-pages-{part_num}.xml"
        write_urlset(chunk_path, [(u, None, None) for u in chunk])
        child_sitemaps.append(f"{BASE_URL}/sitemaps/sitemap-pages-{part_num}.xml")

    # 3. Write standards-compliant <sitemapindex> at sitemap.xml
    idx_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for sm_url in child_sitemaps:
        idx_lines.append(f"  <sitemap><loc>{escape(sm_url)}</loc><lastmod>{today}</lastmod></sitemap>")
    idx_lines.append("</sitemapindex>\n")
    (ROOT / "sitemap.xml").write_text("\n".join(idx_lines), encoding="utf-8")

    print(
        f"build_sitemaps: sitemap.xml index -> {len(child_sitemaps)} child sitemaps "
        f"(core={len(core_urls)}, pages={len(page_urls):,}, max_per_file={CHUNK_SIZE:,})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
