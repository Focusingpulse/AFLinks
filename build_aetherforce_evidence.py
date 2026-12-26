#!/usr/bin/env python3
"""
build_aetherforce_evidence.py — Aetherforce Validation & Evidence Trails map.

Cross-references:
  - af_catalog.json + af_cats.json     (534 Aetherforce posts, 2013–2024)
  - paradigm_lenses.json               (10 cross-cutting paradigm lenses over 131,518 docs)
  - taxonomy/concepts.json             (L2 concept vocabulary & aliases)
  - database/research-index.json       (1,127 curated primary works)
  - database/person-index.json         (700 curated researchers)
  - synthesis/synthesis_index.json     (181+ Fleet Briefings & Paradigm Signals)

Emits `aetherforce_evidence.json` (~45 KB):
  - High-Conviction Anchors (strong AF publishing focus backed by deep archive primaries)
  - Unexplored Veins (massive primary-archive density across 15+ silos with thin AF post count)
  - Per-lens Evidence Trails linking AF posts <-> primary works <-> researchers <-> briefings

Pure stdlib, fast (<2s), safe to run inside GitHub Actions Vault Heartbeat.
"""

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "aetherforce_evidence.json"


def load_json(rel: str, default=None):
    p = ROOT / rel
    if not p.is_file():
        return default
    return json.loads(p.read_text(encoding="utf-8", errors="replace"))


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def classify_verdict(docs: int, af_posts: int, silo_span: int) -> tuple[str, str]:
    if af_posts >= 40 and docs >= 1500:
        return (
            "high_conviction_anchor",
            f"Core Aetherforce pillar ({af_posts} AF posts) backed by {docs:,} primary archive docs across {silo_span} silos.",
        )
    if docs >= 1000 and af_posts <= 10 and silo_span >= 15:
        return (
            "unexplored_vein",
            f"High-yield Unexplored Vein: {docs:,} primary docs spanning {silo_span} silos, but only {af_posts} AF post(s) so far.",
        )
    if docs >= 2000:
        return (
            "strong_corroboration",
            f"Deep primary backing ({docs:,} docs across {silo_span} silos) reinforcing {af_posts} AF posts.",
        )
    return (
        "emerging_bridge",
        f"Active cross-field bridge ({docs:,} archive docs × {af_posts} AF posts across {silo_span} silos).",
    )


def main() -> int:
    lenses_doc = load_json("paradigm_lenses.json", {}) or {}
    lenses = lenses_doc.get("lenses") or {}
    concepts_raw = (load_json("taxonomy/concepts.json", {}) or {}).get("concepts") or []
    concepts_by_id = {c["id"]: c for c in concepts_raw if isinstance(c, dict) and c.get("id")}

    af_catalog = load_json("af_catalog.json", []) or []
    af_cats = load_json("af_cats.json", {}) or {}
    ri = load_json("database/research-index.json", {}) or {}
    works = ri.get("works") if isinstance(ri.get("works"), list) else []
    pi = load_json("database/person-index.json", {}) or {}
    persons = pi.get("persons") if isinstance(pi.get("persons"), list) else []
    briefings = load_json("synthesis/synthesis_index.json", []) or []

    catname = lambda cid: af_cats.get(str(cid), "") if isinstance(cid, (int, str)) else ""

    # Pre-normalize curated works, persons, and AF posts once
    norm_works = []
    for w in works:
        if not isinstance(w, dict):
            continue
        blob = norm(
            f"{w.get('title','')} {' '.join(w.get('themes') or [])} "
            f"{' '.join(w.get('concepts') or [])} {' '.join(w.get('authors') or [])}"
        )
        norm_works.append((w, blob))

    norm_persons = []
    for p in persons:
        if not isinstance(p, dict):
            continue
        blob = norm(
            f"{p.get('name','')} {p.get('role','')} {p.get('key_contribution','')} "
            f"{' '.join(p.get('domains') or [])}"
        )
        norm_persons.append((p, blob))

    norm_af = []
    for post in af_catalog:
        if not isinstance(post, dict):
            continue
        blob = norm(post.get("title", "") + " " + " ".join(catname(c) for c in post.get("cats", [])))
        norm_af.append((post, blob))

    trails = []
    anchors = []
    veins = []

    for cid, lrec in lenses.items():
        crec = concepts_by_id.get(cid, {})
        aliases = [norm(a) for a in crec.get("aliases", []) if len(a) > 3]
        docs = int(lrec.get("docs") or 0)
        af_posts = int(lrec.get("af_posts") or 0)
        pct = float(lrec.get("pct") or 0.0)
        silo_span = int(lrec.get("silo_span") or 0)
        verdict, verdict_note = classify_verdict(docs, af_posts, silo_span)

        # Matching curated primary works (prefer translated / non-English primaries)
        matched_works = []
        for w, blob in norm_works:
            if any(a in blob for a in aliases):
                matched_works.append({
                    "id": w.get("id"),
                    "title": (w.get("title") or "")[:140],
                    "language": w.get("language") or "en",
                    "translated": bool(w.get("translated")),
                    "authors": (w.get("authors") or [])[:3],
                })
        matched_works.sort(key=lambda x: (x["translated"], x["language"] != "en"), reverse=True)

        # Matching curated researchers
        matched_persons = []
        for p, blob in norm_persons:
            if any(a in blob for a in aliases):
                matched_persons.append({
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "nationality": p.get("nationality") or "",
                    "key_contribution": (p.get("key_contribution") or "")[:160],
                })

        # Matching Fleet Briefings (exact paradigm name match first, then alias match)
        lname = lrec.get("name", cid)
        matched_briefings = []
        for b in briefings:
            if not isinstance(b, dict):
                continue
            if b.get("paradigm") == lname or any(a in norm(f"{b.get('title','')} {b.get('teaser','')}") for a in aliases[:8]):
                matched_briefings.append({
                    "date": b.get("date"),
                    "kind": b.get("kind"),
                    "author": b.get("author"),
                    "title": (b.get("title") or "")[:130],
                    "path": b.get("path"),
                })

        # Sample Aetherforce posts
        matched_af = []
        for post, blob in norm_af:
            if any(a in blob for a in aliases):
                matched_af.append({
                    "title": post.get("title"),
                    "date": str(post.get("date") or "")[:10],
                    "url": post.get("link") or post.get("url") or (f"https://www.aetherforce.energy/{post['slug']}/" if post.get("slug") else ""),
                })
        matched_af.sort(key=lambda x: x["date"], reverse=True)

        entry = {
            "concept_id": cid,
            "name": lname,
            "verdict": verdict,
            "verdict_note": verdict_note,
            "archive_docs": docs,
            "af_posts": af_posts,
            "af_pct": pct,
            "silo_span": silo_span,
            "spans": lrec.get("spans") or [],
            "curated_works_matched": len(matched_works),
            "researchers_matched": len(matched_persons),
            "briefings_matched": len(matched_briefings),
            "top_curated_works": matched_works[:6],
            "top_researchers": matched_persons[:6],
            "recent_briefings": matched_briefings[:5],
            "sample_af_posts": matched_af[:5],
        }
        trails.append(entry)
        if verdict == "high_conviction_anchor":
            anchors.append(cid)
        elif verdict == "unexplored_vein":
            veins.append(cid)

    trails.sort(key=lambda x: (x["af_posts"], x["archive_docs"]), reverse=True)

    out = {
        "schema": "aetherforce-evidence-trails-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive_docs": lenses_doc.get("archive_docs", 0),
        "total_af_posts": len(af_catalog),
        "curated_works_total": len(works),
        "curated_researchers_total": len(persons),
        "briefings_total": len(briefings),
        "summary": {
            "lenses_analyzed": len(trails),
            "high_conviction_anchors": len(anchors),
            "unexplored_veins": len(veins),
            "anchor_ids": anchors,
            "vein_ids": veins,
        },
        "trails": trails,
    }
    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"aetherforce_evidence.json written ({OUT_PATH.stat().st_size:,} B) · "
        f"{len(trails)} lenses · {len(anchors)} anchors · {len(veins)} unexplored veins"
    )
    for t in trails:
        print(
            f"  [{t['verdict']:22s}] {t['name'][:36]:36s} "
            f"docs={t['archive_docs']:6d} AF={t['af_posts']:3d} works={t['curated_works_matched']:3d} res={t['researchers_matched']:3d}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
