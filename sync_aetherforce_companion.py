#!/usr/bin/env python3
"""
sync_aetherforce_companion.py — Live Aetherforce Companion Sync & Link Verifier.

Keeps AFLinks synchronized as an authentic, verified companion research archive
to https://www.aetherforce.energy:
  1. Fetches ALL live posts, categories, and key pages from the Aetherforce
     WordPress REST API (/wp-json/wp/v2/posts, /categories, /pages).
  2. Updates af_catalog.json and af_cats.json cleanly (preserving full metadata
     plus slug/link) and computes exact diffs (new posts, changed URLs, removed).
  3. Live-checks EVERY outbound aetherforce.energy URL embedded across all root
     HTML pages (including JS AF_BASE / AF_LINKS / AF_SHOP templates) to detect
     404s, redirects, and moved slugs.
  4. Writes aetherforce_companion_sync.json with full telemetry, newest Aetherforce
     posts, live companion hubs, and any broken/redirected links needing repair.

Pure stdlib, safe to run manually or inside weekly GitHub Actions.
"""

import concurrent.futures
import datetime as dt
import html as html_mod
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WP_API = "https://www.aetherforce.energy/wp-json/wp/v2"
UA = "Mozilla/5.0 (compatible; AetherforceVaultCompanion/2.0; +https://focusingpulse.github.io/AFLinks/)"


def fetch_json(url: str, timeout: int = 25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        total_pages = int(r.headers.get("X-WP-TotalPages", "1") or "1")
        total_items = int(r.headers.get("X-WP-Total", "0") or "0")
        return json.loads(r.read().decode("utf-8", errors="replace")), total_pages, total_items


def fetch_all_wp(endpoint: str, fields: str) -> list[dict]:
    items = []
    page = 1
    while True:
        url = f"{WP_API}/{endpoint}?per_page=100&page={page}&_fields={fields}"
        try:
            batch, total_pages, _ = fetch_json(url)
        except urllib.error.HTTPError as e:
            if e.code == 400 and page > 1:
                break
            raise
        if not isinstance(batch, list) or not batch:
            break
        items.extend(batch)
        if page >= total_pages:
            break
        page += 1
    return items


def clean_title(obj) -> str:
    raw = obj.get("rendered", "") if isinstance(obj, dict) else str(obj or "")
    return html_mod.unescape(re.sub(r"<[^>]+>", "", raw)).strip()


def extract_outbound_af_urls() -> dict[str, list[str]]:
    """Return {url: [html_files...]} for every aetherforce.energy URL across root HTML."""
    found: dict[str, set[str]] = {}
    for p in sorted(ROOT.glob("*.html")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        urls = set()
        for m in re.finditer(r"https?://(?:www\.)?aetherforce\.energy[^\s'\"<>)]*", txt):
            u = m.group(0).rstrip(".,;:")
            # Skip JS template prefixes without trailing slug if matched mid-string
            if "{query}" in u or "${" in u:
                continue
            urls.add(u)
        for m in re.finditer(r"AF_BASE\s*\+\s*['\"]([^'\"]+)['\"]", txt):
            urls.add("https://www.aetherforce.energy" + m.group(1))
        for m in re.finditer(r"AF_LINKS\s*\+\s*['\"]([^'\"]+)['\"]", txt):
            urls.add("https://www.aetherforce.energy/resources/links/" + m.group(1))
        for m in re.finditer(r"AF_SHOP\s*\+\s*['\"]([^'\"]+)['\"]", txt):
            urls.add("https://www.aetherforce.energy/shop-2/" + m.group(1))
        for u in urls:
            found.setdefault(u, set()).add(p.name)
    return {u: sorted(files) for u, files in sorted(found.items())}


def check_url(url: str, timeout: int = 15) -> dict:
    """Check HTTP status and final resolved URL (catching 301/302 redirects and 404s)."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                final_url = r.geturl()
                redirected = final_url.rstrip("/") != url.rstrip("/")
                return {
                    "url": url,
                    "status": r.status,
                    "final_url": final_url,
                    "redirected": redirected,
                    "ok": 200 <= r.status < 400,
                }
        except urllib.error.HTTPError as e:
            if e.code in (405, 403) and method == "HEAD":
                continue
            return {
                "url": url,
                "status": e.code,
                "final_url": getattr(e, "url", url),
                "redirected": False,
                "ok": False,
            }
        except Exception as e:
            if method == "HEAD":
                continue
            return {
                "url": url,
                "status": None,
                "final_url": url,
                "redirected": False,
                "ok": False,
                "error": f"{type(e).__name__}: {e}",
            }
    return {"url": url, "status": None, "final_url": url, "redirected": False, "ok": False}


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Load previous catalog for honest diffing
    old_cat_path = ROOT / "af_catalog.json"
    old_cat = json.loads(old_cat_path.read_text(encoding="utf-8")) if old_cat_path.is_file() else []
    old_by_id = {p.get("id"): p for p in old_cat if isinstance(p, dict) and p.get("id") is not None}

    # 1. Fetch live posts, categories, and pages from aetherforce.energy
    raw_posts = fetch_all_wp("posts", "id,date,slug,link,title,categories")
    raw_cats = fetch_all_wp("categories", "id,name,slug,count")
    raw_pages = fetch_all_wp("pages", "id,date,modified,slug,link,title")

    new_cat = []
    for p in raw_posts:
        new_cat.append({
            "id": p["id"],
            "date": str(p.get("date") or "")[:10],
            "title": clean_title(p.get("title")),
            "slug": p.get("slug") or "",
            "link": p.get("link") or "",
            "cats": p.get("categories") or [],
        })
    new_cat.sort(key=lambda x: (x["date"], x["id"]))

    # Safety floor: never clobber af_catalog.json with an empty/partial API hiccup
    if len(new_cat) < max(400, int(len(old_cat) * 0.85)):
        print(f"ABORT: WP API returned only {len(new_cat)} posts (previous {len(old_cat)})", file=sys.stderr)
        return 1

    new_cats_map = {str(c["id"]): html_mod.unescape(c.get("name", "")) for c in raw_cats if c.get("id") is not None}

    new_by_id = {p["id"]: p for p in new_cat}
    added_posts = [p for pid, p in new_by_id.items() if pid not in old_by_id]
    added_posts.sort(key=lambda x: x["date"], reverse=True)
    removed_ids = sorted(pid for pid in old_by_id if pid not in new_by_id)
    moved_links = []
    for pid, np in new_by_id.items():
        if pid in old_by_id:
            old_link = (old_by_id[pid].get("link") or "").rstrip("/")
            new_link = (np.get("link") or "").rstrip("/")
            if old_link and new_link and old_link != new_link:
                moved_links.append({"id": pid, "title": np["title"], "old_link": old_link, "new_link": new_link})

    # Write refreshed af_catalog.json & af_cats.json
    old_cat_path.write_text(json.dumps(new_cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (ROOT / "af_cats.json").write_text(json.dumps(new_cats_map, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. Live-verify EVERY outbound aetherforce.energy URL across root HTML pages
    url_map = extract_outbound_af_urls()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(check_url, u): u for u in url_map}
        for f in concurrent.futures.as_completed(futs):
            res = f.result()
            res["used_in"] = url_map[res["url"]]
            results.append(res)
    results.sort(key=lambda r: (r["ok"], r["url"]))

    broken = [r for r in results if not r["ok"]]
    redirected = [r for r in results if r["ok"] and r["redirected"]]
    healthy = [r for r in results if r["ok"] and not r["redirected"]]

    # Key live companion pages on aetherforce.energy
    key_pages = [
        {
            "title": clean_title(pg.get("title")),
            "slug": pg.get("slug", ""),
            "link": pg.get("link", ""),
            "modified": str(pg.get("modified") or "")[:10],
        }
        for pg in raw_pages
        if pg.get("link")
    ]
    key_pages.sort(key=lambda x: x["modified"], reverse=True)

    sync_report = {
        "schema": "aetherforce-companion-sync-v1",
        "generated_at": now,
        "companion_target": "https://www.aetherforce.energy/",
        "catalog": {
            "previous_posts": len(old_cat),
            "live_posts": len(new_cat),
            "added_count": len(added_posts),
            "removed_count": len(removed_ids),
            "moved_links_count": len(moved_links),
            "live_categories": len(new_cats_map),
            "date_range": [new_cat[0]["date"], new_cat[-1]["date"]] if new_cat else [],
        },
        "newest_posts": list(reversed(new_cat[-20:])),
        "added_since_last_sync": added_posts,
        "moved_post_links": moved_links,
        "live_pages": key_pages[:30],
        "outbound_link_audit": {
            "total_checked": len(results),
            "healthy_200": len(healthy),
            "redirected": len(redirected),
            "broken": len(broken),
            "broken_links": broken,
            "redirected_links": redirected,
        },
    }
    (ROOT / "aetherforce_companion_sync.json").write_text(
        json.dumps(sync_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    fleet_dir = ROOT / "fleet"
    fleet_dir.mkdir(exist_ok=True)
    (fleet_dir / "companion-sync-status.json").write_text(
        json.dumps({
            "member": "aetherforce-companion-sync",
            "last_run": now,
            "last_status": "ok" if not broken else "warn",
            "last_summary": (
                f"Synced {len(new_cat)} live aetherforce.energy posts ({len(new_cats_map)} cats, "
                f"{new_cat[0]['date']}..{new_cat[-1]['date']}) · {len(healthy)}/{len(results)} outbound links verified."
            ),
            "runner": "github-actions",
            "source": "fleet/companion-sync-status.json (public-repo channel)",
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        f"Aetherforce Companion Sync complete: {len(old_cat)} -> {len(new_cat)} posts "
        f"(+{len(added_posts)} new, -{len(removed_ids)} removed, {len(moved_links)} moved, {len(new_cats_map)} cats)"
    )
    print(f"Date range: {new_cat[0]['date']} .. {new_cat[-1]['date']}")
    print(
        f"Outbound aetherforce.energy links checked: {len(results)} total | "
        f"{len(healthy)} healthy | {len(redirected)} redirected | {len(broken)} BROKEN"
    )
    if added_posts:
        print("\n=== NEW AETHERFORCE POSTS SINCE LAST SYNC ===")
        for p in added_posts[:25]:
            print(f"  {p['date']} | {p['title'][:75]} | {p['link']}")
    if broken:
        print("\n=== BROKEN AETHERFORCE LINKS FOUND ===")
        for b in broken:
            print(f"  HTTP {b['status']} | {b['url']} (in {', '.join(b['used_in'])})")
    if redirected:
        print("\n=== REDIRECTED AETHERFORCE LINKS FOUND ===")
        for r in redirected[:20]:
            print(f"  {r['url']} -> {r['final_url']} (in {', '.join(r['used_in'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
