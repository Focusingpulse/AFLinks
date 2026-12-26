#!/usr/bin/env python3
"""
build_curated_recall.py — Compact (<200 KB) semantic recall & concept-tracing index
over the Aetherforce Knowledge Vault's curated gems (PHASES.md Phase 3).

Indexes:
  - All Fleet Briefings & Paradigm Signal Reports (synthesis/synthesis_index.json)
  - All Wrong-Turn Death Certificates (synthesis/death-certificates/*.json)
  - Flagship translated / multi-concept curated works (database/research-index.json)

Computes pure-stdlib TF-IDF + L2 concept-weighted cosine similarity across curated
items and stores the top-5 semantic neighbors + shared concept/keyword bridges for
every item in `curated_recall.json` (<200 KB — instant phone load, zero backend).

Usage:
  python3 build_curated_recall.py
"""

import collections
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "curated_recall.json"

STOP = {
    "the", "and", "for", "that", "with", "from", "this", "into", "over", "under",
    "about", "have", "been", "were", "their", "they", "what", "when", "where",
    "which", "while", "more", "than", "also", "only", "does", "not", "are", "was",
    "its", "how", "why", "who", "all", "one", "two", "new", "report", "signal",
    "paradigm", "synthesis", "scout", "finds", "aetherforce", "archive", "vault",
    "fleet", "work", "works", "study", "paper", "research", "using", "between",
}


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return default


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z][a-z0-9_]{2,}", (text or "").lower())
    return [t for t in toks if t not in STOP and not t.isdigit()]


def main() -> int:
    items = []

    # 1. Fleet Briefings & Paradigm Signals
    briefings = load_json(ROOT / "synthesis" / "synthesis_index.json", []) or []
    for b in briefings:
        if not isinstance(b, dict) or not b.get("slug"):
            continue
        toks = tokenize(f"{b.get('title','')} {b.get('title','')} {b.get('teaser','')} {b.get('founder_lane','')} {b.get('paradigm','')}")
        items.append({
            "id": "briefing:" + b["slug"],
            "kind": b.get("kind") or "briefing",
            "title": (b.get("title") or "")[:120],
            "date": b.get("date") or "",
            "path": b.get("path") or "",
            "tokens": toks,
        })

    # 2. Wrong-Turn Death Certificates
    dc_dir = ROOT / "synthesis" / "death-certificates"
    if dc_dir.is_dir():
        for p in sorted(dc_dir.glob("*.json")):
            if p.name == "index.json":
                continue
            dc = load_json(p)
            if not isinstance(dc, dict) or not dc.get("slug"):
                continue
            toks = tokenize(f"{dc.get('claim','')} {dc.get('claim','')} {dc.get('wrong_mechanism','')} {dc.get('retry_now','')}")
            items.append({
                "id": "death_cert:" + dc["slug"],
                "kind": "death-certificate",
                "title": (dc.get("claim") or dc["slug"])[:120],
                "date": str(dc.get("generated_by") or "")[-10:],
                "path": f"synthesis/death-certificates/{p.name}",
                "tokens": toks,
            })

    # 3. Top curated translated / high-concept works (capped at 120 to keep file <200 KB)
    ri = load_json(ROOT / "database" / "research-index.json", {}) or {}
    works = ri.get("works") if isinstance(ri.get("works"), list) else []
    ranked_works = sorted(
        [w for w in works if isinstance(w, dict) and w.get("id") and w.get("title")],
        key=lambda w: (bool(w.get("translated")), len(w.get("concepts") or []), len(w.get("themes") or [])),
        reverse=True,
    )[:120]
    for w in ranked_works:
        concepts_boost = " ".join(w.get("concepts") or [])
        toks = tokenize(f"{w.get('title','')} {concepts_boost} {concepts_boost} {' '.join(w.get('themes') or [])}")
        items.append({
            "id": "work:" + w["id"],
            "kind": "curated-work",
            "title": str(w.get("title"))[:120],
            "date": str(w.get("date") or "")[:10],
            "path": w.get("file") or "",
            "tokens": toks,
        })

    # Compute IDF across curated corpus
    n_docs = len(items)
    df = collections.Counter()
    for it in items:
        for t in set(it["tokens"]):
            df[t] += 1
    idf = {t: math.log((n_docs + 1) / (c + 1)) + 1.0 for t, c in df.items() if c >= 2}

    # Build normalized sparse TF-IDF vectors
    vecs = []
    for it in items:
        tf = collections.Counter(it["tokens"])
        v = {t: (1.0 + math.log(cnt)) * idf[t] for t, cnt in tf.items() if t in idf}
        norm_val = math.sqrt(sum(val * val for val in v.values())) or 1.0
        vecs.append({t: val / norm_val for t, val in v.items()})

    # Precompute top-5 semantic neighbors per curated item
    records = []
    for i, it in enumerate(items):
        vi = vecs[i]
        scores = []
        if vi:
            for j, vj in enumerate(vecs):
                if i == j or not vj:
                    continue
                shared = vi.keys() & vj.keys()
                if not shared:
                    continue
                sim = sum(vi[t] * vj[t] for t in shared)
                if sim >= 0.14:
                    top_terms = sorted(shared, key=lambda t: vi[t] * vj[t], reverse=True)[:3]
                    scores.append((sim, j, top_terms))
        scores.sort(key=lambda x: x[0], reverse=True)
        neighbors = [
            {
                "id": items[j]["id"],
                "title": items[j]["title"][:85],
                "kind": items[j]["kind"],
                "score": round(sim, 3),
                "via": terms,
            }
            for sim, j, terms in scores[:5]
        ]
        records.append({
            "id": it["id"],
            "kind": it["kind"],
            "title": it["title"],
            "date": it["date"],
            "path": it["path"],
            "related": neighbors,
        })

    out = {
        "schema": "curated-semantic-recall-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "items_indexed": len(records),
        "vocab_size": len(idf),
        "records": records,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    sz = OUT_PATH.stat().st_size
    linked = sum(1 for r in records if r["related"])
    print(f"curated_recall.json written ({sz:,} B / {sz/1024:.1f} KB) · {len(records)} gems · {linked} linked · vocab={len(idf)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
