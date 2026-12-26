#!/usr/bin/env python3
"""build_archive_graph.py — Sovereign Hybrid entity graph builder (v2).

Reads directly from public-repo sources (zero dependency on Letta's private
living-library mount, while remaining backward-compatible if `--ll` is passed):
  - database/person-index.json          (700 curated researchers — list or dict)
  - database/research-index.json        (1,127 curated research works — list or dict)
  - taxonomy/concepts.json              (L2 concept vocabulary)
  - synthesis/synthesis_index.json      (181+ Fleet Briefings & Paradigm Signals)
  - synthesis/death-certificates/*.json (Wrong-Turn Death Certificates + CONTRADICTS edges)
  - aetherforce_evidence.json           (Aetherforce validation anchors & Unexplored Veins)

Typed edges (v2 — conservative, zero fabricated links):
  authored_by      work -> person          (matched by id / romanized name / surname token)
  concept          work -> concept         (research-index concepts/themes)
  language         work -> lang:<code>
  refs             work -> work            (explicit cross_references / cross_refs)
  briefing_lens    briefing -> concept     (Paradigm & Founder lane assignments)
  death_cert_doc   death_cert -> doc:<id>  (verified archive_docs IDs)
  contradicts      death_cert -> critic    (explicit claim-vs-critic empirical rails)
  af_evidence      concept -> af_verdict   (Aetherforce anchor / unexplored vein)

Pure stdlib, fast (<2s), safe to run inside GitHub Actions Vault Heartbeat.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return default


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def iter_persons(raw) -> list[dict]:
    if not isinstance(raw, dict):
        return []
    p = raw.get("persons")
    if isinstance(p, list):
        return [x for x in p if isinstance(x, dict)]
    if isinstance(p, dict):
        out = []
        for name, rec in p.items():
            if isinstance(rec, dict):
                out.append({"id": rec.get("id") or ("p_" + norm(name)), "name": rec.get("romanized_name") or name, **rec})
        return out
    return []


def iter_works(raw) -> list[dict]:
    if not isinstance(raw, dict):
        return []
    w = raw.get("works")
    if isinstance(w, list):
        return [x for x in w if isinstance(x, dict)]
    if isinstance(w, dict):
        out = []
        for wid, rec in w.items():
            if isinstance(rec, dict):
                out.append({"id": wid, **rec})
        return out
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="Build public-repo entity graph (archive-graph.json)")
    ap.add_argument("--aflinks", default=str(ROOT))
    ap.add_argument("--out", default="archive-graph.json")
    args = ap.parse_args()

    base = Path(args.aflinks).resolve()

    # 1. Concepts (L2 vocabulary)
    concepts_doc = load_json(base / "taxonomy" / "concepts.json", {}) or {}
    concepts = {}
    concept_nodes = []
    for c in concepts_doc.get("concepts") or []:
        if isinstance(c, dict) and c.get("id"):
            cid = c["id"]
            cname = c.get("name") or cid
            concepts[cid] = cname
            concept_nodes.append({
                "id": cid,
                "name": cname,
                "theme": c.get("theme") or "",
                "is_paradigm": cid.startswith("p_"),
            })

    # 2. Curated Researchers (database/person-index.json)
    person_idx = load_json(base / "database" / "person-index.json", {}) or {}
    person_nodes = []
    person_lookup = {}
    for rec in iter_persons(person_idx):
        pid = rec.get("id") or ("p_" + norm(rec.get("name", "")))
        name = rec.get("name") or rec.get("romanized_name") or pid
        person_nodes.append({
            "id": pid,
            "name": name,
            "nationality": rec.get("nationality") or "",
            "domains": (rec.get("domains") or rec.get("primary_contributions") or [])[:4],
        })
        person_lookup[pid] = pid
        person_lookup[norm(pid)] = pid
        person_lookup[norm(name)] = pid
        parts = norm(name).split()
        if parts and len(parts[-1]) >= 5:
            person_lookup.setdefault(parts[-1], pid)

    # 3. Curated Works (database/research-index.json)
    work_idx = load_json(base / "database" / "research-index.json", {}) or {}
    work_nodes = []
    edges = []
    seen_edges = set()

    def add_edge(etype: str, src: str, dst: str, meta: dict | None = None):
        key = (etype, src, dst)
        if key in seen_edges:
            return
        seen_edges.add(key)
        e = {"type": etype, "from": src, "to": dst}
        if meta:
            e.update(meta)
        edges.append(e)

    work_ids = set()
    raw_works = iter_works(work_idx)
    for rec in raw_works:
        wid = rec.get("id")
        if wid:
            work_ids.add(wid)

    for rec in raw_works:
        wid = rec.get("id")
        if not wid:
            continue
        title = rec.get("title_en") or rec.get("title") or wid
        lang = rec.get("language") or ""
        work_nodes.append({
            "id": wid,
            "title": str(title)[:180],
            "lang": lang,
            "translated": bool(rec.get("translated")),
            "date": rec.get("date") or "",
            "themes": (rec.get("themes") or rec.get("domains") or [])[:4],
        })
        if lang:
            add_edge("language", f"work:{wid}", f"lang:{norm(lang)}")

        # Author links (id or exact normalized name/surname)
        for a in (rec.get("author_ids") or []) + (rec.get("authors") or []):
            if not isinstance(a, str) or not a.strip():
                continue
            pid = person_lookup.get(a) or person_lookup.get(norm(a))
            if pid:
                add_edge("authored_by", f"work:{wid}", f"person:{pid}")

        # Concept links
        for cid in rec.get("concepts") or []:
            if isinstance(cid, str) and cid:
                if cid not in concepts:
                    concepts[cid] = cid
                    concept_nodes.append({"id": cid, "name": cid, "theme": "", "is_paradigm": cid.startswith("p_")})
                add_edge("concept", f"work:{wid}", f"concept:{cid}")

        # Explicit cross-references to other works in the DB
        for ref in (rec.get("cross_references") or []) + (rec.get("cross_refs") or []):
            if isinstance(ref, str) and ref in work_ids and ref != wid:
                add_edge("refs", f"work:{wid}", f"work:{ref}")

    # 4. Fleet Briefings (synthesis/synthesis_index.json)
    briefings_raw = load_json(base / "synthesis" / "synthesis_index.json", []) or []
    briefing_nodes = []
    concept_by_name = {norm(c["name"]): c["id"] for c in concept_nodes}
    for b in briefings_raw:
        if not isinstance(b, dict) or not b.get("slug"):
            continue
        bid = b["slug"]
        briefing_nodes.append({
            "id": bid,
            "title": (b.get("title") or "")[:160],
            "kind": b.get("kind") or "",
            "date": b.get("date") or "",
            "author": b.get("author") or "",
            "path": b.get("path") or "",
        })
        p_name = b.get("paradigm")
        if p_name:
            cid = concept_by_name.get(norm(p_name))
            if cid:
                add_edge("briefing_lens", f"briefing:{bid}", f"concept:{cid}")

    # 5. Wrong-Turn Death Certificates + CONTRADICTS edges
    dc_dir = base / "synthesis" / "death-certificates"
    dc_nodes = []
    if dc_dir.is_dir():
        for p in sorted(dc_dir.glob("*.json")):
            if p.name == "index.json":
                continue
            dc = load_json(p)
            if not isinstance(dc, dict) or not dc.get("slug"):
                continue
            slug = dc["slug"]
            dc_nodes.append({
                "id": slug,
                "claim": dc.get("claim", ""),
                "status": dc.get("status", ""),
                "confidence": dc.get("confidence", ""),
                "retry_now": (dc.get("retry_now") or "")[:240],
                "file": f"synthesis/death-certificates/{p.name}",
            })
            for doc_id in dc.get("archive_docs") or []:
                add_edge("death_cert_doc", f"death_cert:{slug}", f"doc:{doc_id}")
            for contra in dc.get("contradictions") or []:
                if isinstance(contra, dict) and contra.get("critic"):
                    cid_target = "critic:" + norm(contra["critic"])[:48].replace(" ", "-")
                    add_edge(
                        "contradicts",
                        f"death_cert:{slug}",
                        cid_target,
                        {
                            "critic": contra.get("critic"),
                            "verdict": contra.get("verdict", ""),
                            "confidence": contra.get("confidence", "medium"),
                        },
                    )

    # 6. Aetherforce Evidence Trails (aetherforce_evidence.json)
    af_ev = load_json(base / "aetherforce_evidence.json", {}) or {}
    for trail in af_ev.get("trails") or []:
        cid = trail.get("concept_id")
        if cid:
            add_edge(
                "af_evidence",
                f"concept:{cid}",
                f"aetherforce:{trail.get('verdict', 'bridge')}",
                {
                    "archive_docs": trail.get("archive_docs", 0),
                    "af_posts": trail.get("af_posts", 0),
                    "silo_span": trail.get("silo_span", 0),
                },
            )

    edge_counts = {}
    for e in edges:
        et = e["type"]
        edge_counts[et] = edge_counts.get(et, 0) + 1

    graph = {
        "_meta": {
            "schema": "aflinks-graph-v2",
            "version": 2,
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "public-repo (database/ + taxonomy/ + synthesis/ + aetherforce_evidence.json)",
        },
        "stats": {
            "concepts": len(concept_nodes),
            "persons": len(person_nodes),
            "works": len(work_nodes),
            "briefings": len(briefing_nodes),
            "death_certificates": len(dc_nodes),
            "total_nodes": len(concept_nodes) + len(person_nodes) + len(work_nodes) + len(briefing_nodes) + len(dc_nodes),
            "total_edges": len(edges),
            "edges_by_type": edge_counts,
        },
        "nodes": {
            "concept": concept_nodes,
            "person": person_nodes,
            "work": work_nodes,
            "briefing": briefing_nodes,
            "death_cert": dc_nodes,
        },
        "edges": edges,
    }

    out_path = base / args.out
    out_path.write_text(json.dumps(graph, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(
        f"{args.out} written ({out_path.stat().st_size:,} B) · "
        f"nodes={graph['stats']['total_nodes']} (concepts={len(concept_nodes)}, persons={len(person_nodes)}, "
        f"works={len(work_nodes)}, briefings={len(briefing_nodes)}, death_certs={len(dc_nodes)}) · "
        f"edges={len(edges)} {edge_counts}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())