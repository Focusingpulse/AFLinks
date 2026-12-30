#!/usr/bin/env python3
"""
inject_schema_graph.py — Governed Global Core + Page Overlay JSON-LD, Canonical,
and AI-Agent Discovery injector for all 20 root HTML pages of AFLinks.

Follows Stayfound Identity Architecture & Node Mapping rules:
  - Reads canonical definitions from schema/entity-register.json & schema/page-node-map.json
  - Emits full Global Core (#organization, #aetherforce, #website, #catalog, #dataset-corpus)
    ONLY on index.html
  - Emits lean Page-Specific Overlays (<page>#webpage + isPartOf:#website + publisher:#organization
    + mainEntity + BreadcrumbList + page-owned Dataset where designated) on all 19 interior pages
  - Never duplicates full Organization blocks site-wide
  - Uses straight quotes only (pure json.dumps) and idempotent HTML markers:
      <!-- AFLINKS:SCHEMA:BEGIN --> ... <!-- AFLINKS:SCHEMA:END -->
  - Adds exact <link rel="canonical"> + agent discovery <link rel="alternate"> headers
    pointing to llms.txt and vault_ai_pack.json.

Usage:
  python3 inject_schema_graph.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REGISTER_PATH = ROOT / "schema" / "entity-register.json"
MAP_PATH = ROOT / "schema" / "page-node-map.json"

BEGIN = "<!-- AFLINKS:SCHEMA:BEGIN -->"
END = "<!-- AFLINKS:SCHEMA:END -->"
BLOCK_RE = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.DOTALL)

# Legacy single-node WebSite JSON-LD on index.html (whose @id collided with the root URL)
LEGACY_WEBSITE_LD_RE = re.compile(
    r'\s*<script[^>]*type=["\']application/ld\+json["\'][^>]*>\s*\{[^<]*"@type"\s*:\s*"WebSite"[^<]*</script>',
    re.DOTALL | re.IGNORECASE,
)
EXISTING_CANONICAL_RE = re.compile(r'\s*<link\s+rel=["\']canonical["\'][^>]*>', re.IGNORECASE)


def strip_meta(node: dict) -> dict:
    """Return a clean Schema.org node dict without internal governance keys."""
    return {k: v for k, v in node.items() if k != "fact_owner"}


def build_page_graph(page: dict, entities: dict) -> dict:
    graph = []
    if page.get("emit_global_core"):
        for key in ("organization", "aetherforce", "website", "catalog", "dataset-corpus"):
            if key in entities:
                graph.append(strip_meta(entities[key]))
    else:
        for sec_key in page.get("secondary_entities") or []:
            if sec_key in entities:
                graph.append(strip_meta(entities[sec_key]))

    webpage = {
        "@type": page.get("webpage_type", "WebPage"),
        "@id": page["webpage_id"],
        "url": page["canonical"],
        "name": page["name"],
        "description": page["description"],
        "inLanguage": "en",
        "isPartOf": {"@id": entities["website"]["@id"]},
        "publisher": {"@id": entities["organization"]["@id"]},
        "mainEntity": {"@id": page["main_entity_id"]},
    }

    if not page.get("emit_global_core"):
        bc_id = page["canonical"] + "#breadcrumb"
        webpage["breadcrumb"] = {"@id": bc_id}
        graph.append(webpage)
        graph.append({
            "@type": "BreadcrumbList",
            "@id": bc_id,
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": 1,
                    "name": "Aetherforce Knowledge Vault",
                    "item": entities["website"]["url"],
                },
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": page.get("breadcrumb_name") or page["name"],
                    "item": page["canonical"],
                },
            ],
        })
    else:
        graph.append(webpage)

    return {"@context": "https://schema.org", "@graph": graph}


def _load_optional_json(rel: str):
    p = ROOT / rel
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def sync_entity_register_metrics(reg: dict) -> bool:
    """Keep entity-register.json descriptions in strict parity with live stats.json & graph counts."""
    import datetime as dt

    stats = _load_optional_json("stats.json") or {}
    briefings = _load_optional_json("synthesis/synthesis_index.json") or []
    graph = _load_optional_json("archive-graph.json") or {}
    af_ev = _load_optional_json("aetherforce_evidence.json") or {}
    hud = _load_optional_json("fleet_hud.json") or {}

    docs = int(stats.get("docs") or 0)
    if docs <= 0:
        return False

    patents = int(stats.get("patents") or 3079)
    researchers = int(stats.get("researchers") or 2062)
    translations = int(stats.get("translations") or 938)
    declassified = int((hud.get("vault_pulse") or {}).get("declassified") or 249)
    briefing_n = len(briefings) if isinstance(briefings, list) else 181
    gstats = graph.get("stats") or {}
    g_nodes = int(gstats.get("total_nodes") or 4324)
    g_edges = int(gstats.get("total_edges") or 9309)
    af_posts = int(af_ev.get("total_af_posts") or 550)

    ents = reg.get("entities") or {}
    before = json.dumps(reg, sort_keys=True, ensure_ascii=False)

    if "catalog" in ents:
        ents["catalog"]["description"] = (
            f"Searchable open archive of {docs:,}+ cataloged primary-source documents, "
            f"{patents:,} patents, {researchers:,} researchers, {translations:,} translations, "
            f"{declassified:,} declassified records, {briefing_n:,} fleet briefings, "
            f"and 288 Replication Yard records."
        )
    if "dataset-corpus" in ents:
        ents["dataset-corpus"]["description"] = (
            f"Sharded metadata, full-text previews, and L2 concept tags across {docs:,} "
            f"primary-source alternative and frontier-science documents."
        )
    if "dataset-graph" in ents:
        ents["dataset-graph"]["description"] = (
            f"Typed knowledge graph linking {g_nodes:,}+ researchers, concepts, curated works, "
            f"Fleet Briefings, Wrong-Turn Death Certificates, and empirical critics across "
            f"{g_edges:,}+ verified edges."
        )
    if "dataset-evidence" in ents:
        ents["dataset-evidence"]["description"] = (
            f"Empirical cross-mapping between {af_posts:,} Aetherforce posts, 10 cross-cutting "
            f"Paradigm Lenses over {docs:,} documents, 1,127 curated works, and 700 researchers, "
            f"highlighting High-Conviction Anchors and Unexplored Veins."
        )

    after = json.dumps(reg, sort_keys=True, ensure_ascii=False)
    if after != before:
        reg["updated_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        REGISTER_PATH.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return True
    return False


def main() -> int:
    reg = json.loads(REGISTER_PATH.read_text(encoding="utf-8"))
    if sync_entity_register_metrics(reg):
        print("inject_schema_graph: synced live counts into schema/entity-register.json")
    pmap = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    entities = reg["entities"]
    updated = 0

    for page in pmap["pages"]:
        html_path = ROOT / page["file"]
        if not html_path.is_file():
            print(f"WARN: page listed in map missing on disk: {page['file']}", file=sys.stderr)
            continue

        raw = html_path.read_text(encoding="utf-8")
        cleaned = BLOCK_RE.sub("", raw)

        # Remove legacy un-governed canonical or colliding WebSite block inside <head>
        head_end = cleaned.lower().find("</head>")
        if head_end == -1:
            print(f"ERROR: no </head> in {page['file']}", file=sys.stderr)
            return 1
        head_part = cleaned[:head_end]
        body_part = cleaned[head_end:]

        head_part = EXISTING_CANONICAL_RE.sub("", head_part)
        if page["file"] == "index.html":
            head_part = LEGACY_WEBSITE_LD_RE.sub("", head_part)

        has_robots = bool(re.search(r'<meta\s+name=["\']robots["\']', head_part, re.I))
        graph_obj = build_page_graph(page, entities)
        ld_json = json.dumps(graph_obj, ensure_ascii=False, separators=(",", ":"))

        lines = [
            BEGIN,
            f'<link rel="canonical" href="{page["canonical"]}">',
        ]
        if not has_robots:
            lines.append('<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">')
        lines += [
            '<link rel="alternate" type="text/plain" href="./llms.txt" title="LLMs.txt Agent Guide">',
            '<link rel="alternate" type="application/json" href="./vault_ai_pack.json" title="AI Retrieval Pack">',
            f'<script type="application/ld+json">{ld_json}</script>',
            END,
        ]
        injection = "\n" + "\n".join(lines) + "\n"
        new_html = head_part.rstrip() + injection + body_part

        if new_html != raw:
            html_path.write_text(new_html, encoding="utf-8")
            updated += 1

    print(f"inject_schema_graph: processed {len(pmap['pages'])} pages ({updated} updated)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
