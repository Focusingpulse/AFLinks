#!/usr/bin/env python3
"""
validate_schema_gate.py — Stayfound 6-Step Release Gate QA Validator for AFLinks.

Implements all 6 Release Gate steps across every governed page and discovery surface:
  01 Capture   — parse every root HTML page in schema/page-node-map.json for JSON-LD,
                 <link rel="canonical">, <title>, <h1>, and agent-discovery <link> tags.
  02 Group     — resolve and group every emitted @id across all 20 templates.
  03 Reconcile — verify valid JSON, straight quotes (zero smart quotes), zero conflicting
                 @types on identical @ids, zero site-wide full Organization duplication on
                 interior pages, and zero private PII patterns.
  04 Resolve   — verify every controlled reference (publisher, isPartOf, mainEntity,
                 includedInDataCatalog, creator, about, dataset, breadcrumb) targets an
                 approved @id in schema/entity-register.json or a registered page/breadcrumb.
  05 Verify    — verify 100% canonical coverage, H1 presence, Sitemap Index compliance
                 (every child sitemap <= 50,000 URLs), robots.txt, llms.txt, llms-full.txt,
                 and .well-known/agent-card.json.
  06 Diff/Sign — write schema/release-gate-report.json and exit 1 on ANY critical blocker.

Usage:
  python3 validate_schema_gate.py
"""

import datetime as dt
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REGISTER_PATH = ROOT / "schema" / "entity-register.json"
MAP_PATH = ROOT / "schema" / "page-node-map.json"
REPORT_PATH = ROOT / "schema" / "release-gate-report.json"

LD_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
CANON_RE = re.compile(r'<link[^>]*rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']', re.I)
CANON_RE_ALT = re.compile(r'<link[^>]*href=["\']([^"\']+)["\'][^>]*rel=["\']canonical["\']', re.I)
H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S | re.I)
SMART_QUOTES = ("\u201c", "\u201d", "\u2018", "\u2019")
PHONE_PII_RE = re.compile(r"\b(?:\+1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")

REF_KEYS = ("publisher", "isPartOf", "mainEntity", "includedInDataCatalog", "creator", "about", "dataset", "breadcrumb")


def iter_ref_ids(val):
    if isinstance(val, dict) and "@id" in val:
        yield val["@id"]
    elif isinstance(val, list):
        for item in val:
            if isinstance(item, dict) and "@id" in item:
                yield item["@id"]


def main() -> int:
    reg = json.loads(REGISTER_PATH.read_text(encoding="utf-8"))
    pmap = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    approved_ids = {e["@id"] for e in reg["entities"].values()}
    for p in pmap["pages"]:
        approved_ids.add(p["webpage_id"])
        approved_ids.add(p["canonical"] + "#breadcrumb")

    blockers = []
    warnings = []
    nodes_by_id = {}
    pages_checked = 0
    canonicals_ok = 0
    ld_blocks_total = 0

    # ── Steps 01–04: Capture, Group, Reconcile, Resolve across all 20 pages ──
    for page in pmap["pages"]:
        fname = page["file"]
        fpath = ROOT / fname
        if not fpath.is_file():
            blockers.append(f"missing page: {fname}")
            continue
        pages_checked += 1
        html = fpath.read_text(encoding="utf-8", errors="replace")

        # Canonical check
        canons = CANON_RE.findall(html) + CANON_RE_ALT.findall(html)
        if len(canons) != 1:
            blockers.append(f"{fname}: expected 1 canonical tag, found {len(canons)}")
        elif canons[0] != page["canonical"]:
            blockers.append(f"{fname}: canonical mismatch ({canons[0]} != {page['canonical']})")
        else:
            canonicals_ok += 1

        # H1 parity check
        if not H1_RE.search(html):
            warnings.append(f"{fname}: no static <h1> found")

        # Agent discovery link check
        if 'href="./llms.txt"' not in html or 'href="./vault_ai_pack.json"' not in html:
            blockers.append(f"{fname}: missing llms.txt or vault_ai_pack.json <link rel=\"alternate\"> discovery header")

        # JSON-LD capture
        blocks = LD_RE.findall(html)
        if not blocks:
            blockers.append(f"{fname}: zero JSON-LD blocks captured")
            continue

        for bi, raw_block in enumerate(blocks):
            ld_blocks_total += 1
            for sq in SMART_QUOTES:
                if sq in raw_block:
                    blockers.append(f"{fname}: smart/curly quote detected in JSON-LD block {bi}")
            if PHONE_PII_RE.search(raw_block):
                blockers.append(f"{fname}: potential phone number PII detected in JSON-LD block {bi}")
            try:
                data = json.loads(raw_block)
            except Exception as e:
                blockers.append(f"{fname}: invalid JSON-LD block {bi}: {e}")
                continue

            graph = data.get("@graph") if isinstance(data, dict) and isinstance(data.get("@graph"), list) else [data]
            for node in graph:
                if not isinstance(node, dict):
                    continue
                nid = node.get("@id")
                ntype = node.get("@type")
                if not nid:
                    continue

                # Step 03: Reconcile (no full Organization pasted on interior pages)
                if not page.get("emit_global_core") and nid == reg["entities"]["organization"]["@id"] and "sameAs" in node:
                    blockers.append(f"{fname}: interior page emitted full Organization node instead of @id reference")

                # Reconcile @type consistency across templates
                prev = nodes_by_id.setdefault(nid, {"types": set(), "pages": []})
                prev["types"].add(str(ntype))
                prev["pages"].append(fname)
                if len(prev["types"]) > 1:
                    blockers.append(f"identity conflict on {nid}: incompatible @types {sorted(prev['types'])}")

                # Step 04: Resolve all controlled predicate edges
                for rk in REF_KEYS:
                    if rk in node:
                        for target_id in iter_ref_ids(node[rk]):
                            if target_id not in approved_ids:
                                blockers.append(f"{fname}: unresolved @id reference {rk} -> {target_id}")

    # ── Step 05: Verify Sitemap Index, robots.txt, llms.txt, llms-full.txt, agent-card.json ──
    sitemap_stats = {"index_valid": False, "child_sitemaps": 0, "total_urls": 0, "max_child_urls": 0}
    sm_path = ROOT / "sitemap.xml"
    try:
        tree = ET.parse(sm_path)
        root_el = tree.getroot()
        if not root_el.tag.endswith("sitemapindex"):
            blockers.append("sitemap.xml is not a <sitemapindex> (flat urlset risks 50k URL cap rejection)")
        else:
            sitemap_stats["index_valid"] = True
            ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            locs = [el.text.strip() for el in root_el.findall(f".//{ns}loc") if el.text]
            sitemap_stats["child_sitemaps"] = len(locs)
            for loc in locs:
                rel = loc.replace(reg["base_url"], "")
                cp = ROOT / rel
                if not cp.is_file():
                    blockers.append(f"sitemap.xml references missing child: {rel}")
                    continue
                ct = ET.parse(cp).getroot()
                cnt = len(ct.findall(f".//{ns}url"))
                sitemap_stats["total_urls"] += cnt
                sitemap_stats["max_child_urls"] = max(sitemap_stats["max_child_urls"], cnt)
                if cnt > 50000:
                    blockers.append(f"child sitemap {rel} has {cnt} URLs (> 50,000 Googlebot limit)")
    except Exception as e:
        blockers.append(f"sitemap.xml parse failure: {e}")

    for req_file in ("robots.txt", "llms.txt", "llms-full.txt", "vault_ai_pack.json", ".well-known/agent-card.json"):
        p = ROOT / req_file
        if not p.is_file() or p.stat().st_size < 100:
            blockers.append(f"missing or empty agent discovery file: {req_file}")

    # Verify llms.txt is not stale (no August 52,701 figure)
    llms_txt = (ROOT / "llms.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "llms.txt").is_file() else ""
    if "52,701" in llms_txt:
        blockers.append("llms.txt still carries stale 52,701 count")

    # Verify .well-known/agent-card.json parses cleanly
    ac_path = ROOT / ".well-known" / "agent-card.json"
    if ac_path.is_file():
        try:
            ac = json.loads(ac_path.read_text(encoding="utf-8"))
            assert ac.get("name") and ac.get("endpoints"), "agent-card missing required keys"
        except Exception as e:
            blockers.append(f".well-known/agent-card.json invalid: {e}")

    # ── Step 06: Diff & Sign Off ──
    report = {
        "schema": "stayfound-release-gate-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PASS" if not blockers else "FAIL",
        "metrics": {
            "pages_checked": pages_checked,
            "canonicals_valid": canonicals_ok,
            "json_ld_blocks_captured": ld_blocks_total,
            "distinct_ids_grouped": len(nodes_by_id),
            "expected_id_coverage_pct": round(100.0 * canonicals_ok / max(1, len(pmap["pages"])), 1),
            "identity_conflicts": sum(1 for b in blockers if "identity conflict" in b),
            "reference_errors": sum(1 for b in blockers if "unresolved @id" in b),
            "sitemap": sitemap_stats,
        },
        "blockers": blockers,
        "warnings": warnings,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"6-Step Release Gate: {report['status']} · pages={pages_checked}/{len(pmap['pages'])} · "
        f"canonicals={canonicals_ok} · json-ld={ld_blocks_total} · ids={len(nodes_by_id)} · "
        f"sitemaps={sitemap_stats['child_sitemaps']} ({sitemap_stats['total_urls']:,} URLs, max/file={sitemap_stats['max_child_urls']:,}) · "
        f"blockers={len(blockers)} warnings={len(warnings)}"
    )
    for b in blockers:
        print(f"  BLOCKER: {b}", file=sys.stderr)
    for w in warnings:
        print(f"  WARN: {w}")
    return 1 if blockers else 0


if __name__ == "__main__":
    sys.exit(main())
