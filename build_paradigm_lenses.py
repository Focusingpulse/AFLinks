#!/usr/bin/env python3
"""
build_paradigm_lenses.py — the Paradigm Map (second dimension).

The 24 filing lenses are SILO buckets (where a doc sits). The paradigm
lenses are the WAY its authors think — cross-cutting schools that connect
the silos. For each paradigm concept in taxonomy/concepts.json (p_* ids):

  docs       = archive docs tagged with it (from index.json `concepts`)
  af_posts   = Aetherforce posts whose title/categories match its aliases
  silo_span  = how many of the 24 filing lenses contain at least one doc
               tagged with it (cross-correlation = how wide the bridge is)
  pct        = af_posts / all AF posts (founding group's weight in this lane)

Writes paradigm_lenses.json consumed by the dial's Paradigm Map mode.
Rebuild after tag_concepts.py or af_catalog.json changes.
"""
import datetime, json, re, os, sys

HEREPATH = os.path.dirname(os.path.abspath(__file__))

def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

def build_matchers(concepts):
    """(concept_id, set-of-normed-alias-tokens-or-phrases)"""
    matchers = []
    for c in concepts:
        aliases = [a for a in c.get("aliases", []) if len(a) > 3]
        matchers.append((c["id"], aliases))
    return matchers

def match_aliases(aliases, text_norm):
    return any(a in text_norm for a in aliases)

def main():
    concepts = {c["id"]: c for c in load_json(os.path.join(HEREPATH, "taxonomy", "concepts.json"))["concepts"]}
    paradigm_ids = [cid for cid in concepts if cid.startswith("p_")]
    import index_io
    idx = index_io.load()
    catalog = load_json(os.path.join(HEREPATH, "af_catalog.json")) if os.path.exists(os.path.join(HEREPATH, "af_catalog.json")) else []

    # AF category map: id -> name (cached), so AF posts score on categories too
    af_cats = {}
    cats_path = os.path.join(HEREPATH, "af_cats.json")
    if os.path.exists(cats_path):
        try:
            af_cats = load_json(cats_path)
        except Exception:
            af_cats = {}
    catname = lambda cid: af_cats.get(str(cid), "") if isinstance(cid, (int, str)) else ""

    total_af = len(catalog)

    # Precompute normalized aliases per paradigm lens once
    lens_aliases = {
        cid: [norm(a) for a in concepts[cid].get("aliases", []) if len(a) > 3]
        for cid in paradigm_ids
    }
    doc_counts = {cid: 0 for cid in paradigm_ids}
    doc_spans = {cid: set() for cid in paradigm_ids}

    # Single pass over the 131k+ corpus (normalizing each doc ONCE instead of len(paradigm_ids) times)
    norm_re = re.compile(r"[^a-z0-9]+")
    for d in idx:
        cs = set(d.get("concepts") or ())
        metas = d.get("meta_categories") or ()
        hay = None
        for cid in paradigm_ids:
            if cid in cs:
                doc_counts[cid] += 1
                if metas:
                    doc_spans[cid].update(metas)
                continue
            if hay is None:
                raw = (d.get("title") or "") + " " + " ".join(d.get("categories") or ()) + " " + (d.get("content_preview") or "")
                hay = norm_re.sub(" ", raw.lower()).strip()
            if any(a in hay for a in lens_aliases[cid]):
                doc_counts[cid] += 1
                if metas:
                    doc_spans[cid].update(metas)

    # Pre-normalize AF catalog entries once
    af_normed = [
        norm(p["title"]) + " " + " ".join(norm(catname(cid2)) for cid2 in p.get("cats", []))
        for p in catalog
    ]

    out = {}
    for cid in paradigm_ids:
        rec = concepts[cid]
        aliases = lens_aliases[cid]
        af_hits = sum(1 for t in af_normed if any(a in t for a in aliases))
        out[cid] = {
            "name": rec.get("name", cid),
            "docs": doc_counts[cid],
            "af_posts": af_hits,
            "pct": round(100 * af_hits / total_af, 1) if total_af else 0,
            "silo_span": len(doc_spans[cid]),
            "spans": sorted(doc_spans[cid])[:12],
        }

    artifacts = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "method": "paradigm concepts (p_*) from taxonomy/concepts.json × archive tags × AF catalog",
        "total_af_posts": total_af,
        "archive_docs": len(idx),
        "lenses": out,
    }
    with open(os.path.join(HEREPATH, "paradigm_lenses.json"), "w", encoding="utf-8") as f:
        json.dump(artifacts, f, indent=1, ensure_ascii=False)

    print("paradigm_lenses.json written")
    print(f"\n{'concept':26s} {'docs':>6s} {'AF':>4s} {'%':>5s} {'span':>5s}  lane")
    for cid, d in sorted(out.items(), key=lambda x: -x[1]["af_posts"]):
        bar = "#" * max(1, d["af_posts"] // 3)
        print(f"{d['name'][:26]:26s} {d['docs']:6d} {d['af_posts']:4d} {d['pct']:5.1f} {d['silo_span']:5d}  {bar}")

if __name__ == "__main__":
    main()
