#!/usr/bin/env python3
"""
ingest_scout_forge.py — Sovereign Hybrid Ingestion & Live Counter Sync for AFLinks.

Bridges the Sovereign Hybrid Scout (sources/2026-12-*.md+) and Forge
(forge/2026-12-*.md+) outputs into the master sharded index (`index_shards/`),
`library_feed.json`, and `daily_counts.json` — strictly additive, idempotent,
and deduplicated so live archive counters climb truthfully on every run.

Guarantees:
  - Zero clobber: preserves all existing 131,518+ index_shards records untouched.
  - Zero duplicates: deduplicates by normalized URL AND normalized arXiv ID.
  - Zero fabricated URLs or fake counts: every added record comes verbatim from
    a verified Scout find or Forge bilingual study dossier.
  - Zero regression on library_feed.json: preserves all legacy 938 translations
    and 522 finds while prepending new Sovereign Hybrid finds & Forge dossiers.

Usage:
  python3 ingest_scout_forge.py [--dry-run]
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
SOVEREIGN_START_DATE = "2026-12-26"
BASE_URL = "https://focusingpulse.github.io/AFLinks"

# Verified legacy baseline frozen on 2026-10-16T19:15:37Z before Sovereign Hybrid revival
LEGACY_BASELINE = {
    "docs": 131518,
    "translations": 938,
    "pages_translated": 16595,
    "patents": 3079,
    "researchers": 2062,
    "declassified": 249,
    "latest_finds_floor": 522,
}

# Baseline snapshot from daily_counts.json[0] (2026-09-17T23:09:07Z) for daily deltas
DAILY_BASELINE = {
    "ts": "2026-09-17T23:09:07Z",
    "docs": 71191,
    "translations": 165,
    "pages_translated": 2986,
    "declassified": 62,
    "researchers": 1138,
    "patents": 2843,
}

URL_RE = re.compile(r"https?://[^\s\)\]>\"'`]+")
ARXIV_ID_RE = re.compile(
    r"arxiv\.org/(?:abs|pdf|html)/((?:[a-z\-]+/\d{7})|(?:\d{4}\.\d{4,5}))(?:v\d+)?(?:\.pdf)?",
    re.I,
)
PATENT_RE = re.compile(
    r"\b((?:US|RU|EP|WO|DE|FR|GB|JP|CN|CH|AU|CA|LU|BE|NL|IT|SU|AT)\d{5,11}[A-Z]\d?)\b"
)

CANONICAL_META_MAP = {
    "water": "Water Structure & Memory",
    "aquaphotomics": "Water Structure & Memory",
    "hydro": "Water Structure & Memory",
    "morphogen": "Biological & Morphogenetic Science",
    "biophoton": "Biological & Morphogenetic Science",
    "bioelectron": "Biological & Morphogenetic Science",
    "biolog": "Biological & Morphogenetic Science",
    "plasma": "Plasma, Torsion & Cosmology",
    "torsion": "Plasma, Torsion & Cosmology",
    "cosmol": "Plasma, Torsion & Cosmology",
    "aether": "Aether, Light & Electricity",
    "ether": "Aether, Light & Electricity",
    "light": "Aether, Light & Electricity",
    "optic": "Optics & Colour Therapy",
    "color": "Optics & Colour Therapy",
    "colour": "Optics & Colour Therapy",
    "electromag": "Electromagnetic Theory",
    "antenna": "Electromagnetic Theory",
    "scalar": "Electromagnetic Theory",
    "tesla": "Electromagnetic Theory",
    "geometry": "Sacred & Projective Geometry",
    "golden": "Sacred & Projective Geometry",
    "fibonacci": "Sacred & Projective Geometry",
    "symmetry": "Sacred & Projective Geometry",
    "agricult": "Regenerative Agriculture",
    "electrocult": "Regenerative Agriculture",
    "biodynamic": "Regenerative Agriculture",
    "soil": "Regenerative Agriculture",
    "goethe": "Goethean & Anthroposophical Science",
    "steiner": "Rudolf Steiner & Anthroposophy",
    "anthroposoph": "Rudolf Steiner & Anthroposophy",
    "radionic": "Radionics, Radiesthesia & Shape Power",
    "radiesthes": "Radionics, Radiesthesia & Shape Power",
    "pendul": "Radionics, Radiesthesia & Shape Power",
    "alchemy": "Material Sciences & Alchemy",
    "transmut": "Material Sciences & Alchemy",
    "lenr": "Alternative Energy Technologies",
    "fusion": "Alternative Energy Technologies",
    "energy": "Alternative Energy Technologies",
    "vortex": "Energy & Transportation",
    "implosion": "Energy & Transportation",
    "gravity": "Challenges to the Standard Model",
    "mach": "Challenges to the Standard Model",
    "inertia": "Challenges to the Standard Model",
    "harmonic": "Harmonics, Rhythms & Cycles",
    "rhythm": "Harmonics, Rhythms & Cycles",
    "cymatic": "Harmonics, Rhythms & Cycles",
    "patent": "Patents & Inventions",
    "weather": "Weather & Geo-Engineering",
    "atmospher": "Weather & Geo-Engineering",
    "conscious": "Frontier Science",
    "intention": "Frontier Science",
    "medic": "Biology, Health & Medicine",
    "health": "Biology, Health & Medicine",
    "psychotron": "Transhumanism & Psychotronic Warfare",
}


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse simple YAML frontmatter delimited by --- lines."""
    meta: dict[str, str] = {}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        return meta, body
    raw_meta, body = m.group(1), m.group(2)
    for line in raw_meta.splitlines():
        kv = re.match(r"^([A-Za-z0-9_\-]+)\s*:\s*(.*)$", line.strip())
        if not kv:
            continue
        k, v = kv.group(1).strip(), kv.group(2).strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
            v = v[1:-1]
        meta[k] = v
    return meta, body


def clean_url(url: str) -> str:
    url = url.strip().rstrip(".,;:!*")
    # Balance trailing parenthesis if unmatched
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1]
    return url


def norm_url(url: str) -> str:
    u = clean_url(url)
    # Strip fragment and trailing slash for dedup comparison
    u = u.split("#", 1)[0].rstrip("/")
    return u.lower()


def arxiv_key(url: str) -> str | None:
    m = ARXIV_ID_RE.search(url)
    return m.group(1).lower() if m else None


def domain_to_source_site(url: str) -> str:
    host = (urlparse(url).netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return re.sub(r"[^a-z0-9]+", "_", host).strip("_") or "web_archive"


def guess_extension_and_filename(url: str, fallback_slug: str) -> tuple[str, str]:
    parsed = urlparse(url)
    path = parsed.path or ""
    base = os.path.basename(path.rstrip("/"))
    low = url.lower()
    if low.endswith(".pdf") or "/pdf/" in low or "downloadpdf" in low:
        ext = ".pdf"
    else:
        ext = ".html"
    if base and len(base) <= 80 and re.search(r"[a-zA-Z0-9]", base):
        fn = re.sub(r"[^A-Za-z0-9._\-]+", "_", base)
        if not os.path.splitext(fn)[1]:
            fn += ext
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", fallback_slug.lower()).strip("-")[:64] or "record"
        fn = f"{slug}{ext}"
    return ext, fn


def map_taxonomy(domains_text: str, founder_lane: str, title: str, has_patent: bool) -> tuple[list[str], list[str]]:
    raw_items = [d.strip() for d in re.split(r"[,;·|]", domains_text or "") if d.strip()]
    cats: list[str] = []
    for item in raw_items:
        clean = re.sub(r"[*_`]+", "", item).strip()
        if clean and clean not in cats:
            cats.append(clean)
    if has_patent and "Patents" not in cats:
        cats.append("Patents")
    if not cats:
        cats = ["Borderland Research"]

    metas: list[str] = []
    if founder_lane:
        fl = founder_lane.strip()
        # Only add founder_lane directly if it's already a canonical meta-category
        if fl in set(CANONICAL_META_MAP.values()):
            metas.append(fl)

    hay = f"{domains_text} {founder_lane} {title}".lower()
    for kw, mc in CANONICAL_META_MAP.items():
        if kw in hay and mc not in metas:
            metas.append(mc)
    if has_patent and "Patents & Inventions" not in metas:
        metas.append("Patents & Inventions")
    if not metas:
        metas = ["Challenges to the Standard Model"]
    return cats[:6], metas[:4]


def extract_primary_person(heading: str, title_line: str) -> str:
    # Look for "Name — Work" or "Name (Year)" pattern at the start of heading
    clean_h = re.sub(r"^\d+\.\s*", "", heading).strip()
    clean_h = re.sub(r"\s*\([^)]*\)\s*$", "", clean_h).strip()
    m = re.match(r"^([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ.\-&\s]{2,42}?)\s*(?:\(\d{4}\))?\s*[—–-]\s+", clean_h)
    if m:
        cand = m.group(1).strip()
        # Avoid generic topic phrases being treated as a person name
        bad_words = {
            "delayed", "gatchina", "portuguese", "superfluid", "medieval", "mach",
            "vortex", "independent", "japanese", "russian", "german", "french",
            "italian", "spanish", "chinese", "polish", "dutch", "arabic", "brazilian",
            "university", "open", "electroculture", "biodynamic", "aquaphotomics",
            "scielo", "eth", "bnf", "gallica", "internet", "cold", "water",
            "acoustic", "magnetic", "solar", "lunar", "torsion", "aether", "ether",
            "scalar", "longitudinal", "plasma", "structured", "subtle",
        }
        words = [w.lower().strip(".,") for w in cand.split()]
        if words and words[0] not in bad_words and len(words) <= 5:
            return cand
    return ""


def strip_md(text: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    s = re.sub(r"[*_`]+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_scout_report(path: Path) -> tuple[dict, list[dict], dict]:
    """Parse one Scout markdown report into candidate doc records + a latest_finds entry."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    report_date = meta.get("date") or path.name[:10]
    founder_lane = meta.get("founder_lane") or ""

    lang_m = re.search(r"\*\*Languages\s*/?\s*Corridors?:\*\*\s*(.+)", body)
    languages = strip_md(lang_m.group(1)) if lang_m else ""

    # Split into numbered ### sections
    sections = re.split(r"(?m)^###\s+", body)
    candidates: list[dict] = []
    finds_summary: list[dict] = []

    for sec in sections[1:]:
        lines = sec.splitlines()
        if not lines:
            continue
        heading = strip_md(lines[0])
        sec_body = "\n".join(lines[1:])

        title_m = re.search(r"-\s*\*\*Title(?:\s*\([^)]*\))?:\*\*\s*(.+)", sec_body)
        domains_m = re.search(r"-\s*\*\*Domain\(s\):\*\*\s*(.+)", sec_body)
        title_text = strip_md(title_m.group(1)) if title_m else re.sub(r"^\d+\.\s*", "", heading).strip()
        domains_text = strip_md(domains_m.group(1)) if domains_m else ""

        # Collect bullet narrative notes for rich content_preview
        note_parts = []
        for ln in lines[1:]:
            s = ln.strip()
            if not s.startswith("- **"):
                continue
            if re.match(r"-\s*\*\*(?:Source URL|Mirror URL|Companion|Open |Full PDF|Biographical|Skeptical Rail URL|Primary URL)", s, re.I):
                continue
            note_parts.append(strip_md(s[2:]))
        narrative = " | ".join(note_parts)
        preview = (
            "[Linked third-party primary source; claims belong to the original author.] "
            + narrative
        )[:1800]

        # Extract URLs from URL-bearing lines first, then fallback to section
        url_entries: list[tuple[str, bool]] = []
        seen_in_sec: set[str] = set()
        for ln in lines[1:]:
            found_urls = [clean_url(u) for u in URL_RE.findall(ln)]
            if not found_urls:
                continue
            is_primary = bool(re.search(r"\*\*Source URL:\*\*|\*\*Primary URL:\*\*", ln, re.I))
            for u in found_urls:
                # Skip internal AFLinks repo links
                if "focusingpulse.github.io/aflinks" in u.lower() or "github.com/focusingpulse/aflinks" in u.lower():
                    continue
                nu = norm_url(u)
                if nu in seen_in_sec:
                    continue
                seen_in_sec.add(nu)
                url_entries.append((u, is_primary))

        if not url_entries:
            continue

        patents = sorted(set(PATENT_RE.findall(sec)))
        cats, metas = map_taxonomy(domains_text, founder_lane, heading + " " + title_text, bool(patents))
        person = extract_primary_person(heading, title_text)

        # Record for library_feed.json latest_finds
        primary_url = next((u for u, p in url_entries if p), url_entries[0][0])
        finds_summary.append({
            "title": re.sub(r"^\d+\.\s*", "", heading).strip()[:180],
            "description": narrative[:320],
            "url": primary_url,
        })

        # Add primary + distinct companion/mirror primary records
        for idx, (u, is_primary) in enumerate(url_entries):
            clean_h = re.sub(r"^\d+\.\s*", "", heading).strip()
            if is_primary or idx == 0:
                doc_title = clean_h[:220]
            else:
                host = (urlparse(u).netloc or "").replace("www.", "")
                tail = os.path.basename(urlparse(u).path.rstrip("/"))
                tag = f"{host}/{tail}" if tail and len(tail) <= 32 else host
                doc_title = f"{clean_h} — Companion Primary ({tag})"[:220]
            ext, fn = guess_extension_and_filename(u, clean_h)
            candidates.append({
                "filename": fn,
                "title": doc_title,
                "type": "document",
                "extension": ext,
                "size_bytes": 0,
                "source_url": u,
                "categories": cats,
                "meta_categories": metas,
                "patent_numbers": patents,
                "primary_person": person,
                "content_preview": preview,
                "last_modified": report_date,
                "source_site": domain_to_source_site(u),
                "concepts": [],
            })

    finds_entry = {
        "date": report_date,
        "file": path.name,
        "scout": meta.get("author") or "Scooter",
        "languages": languages,
        "finds": finds_summary,
    }
    return meta, candidates, finds_entry


def parse_forge_dossier(path: Path) -> tuple[dict, dict, int]:
    """Parse one Forge bilingual dossier into an archive record, translation feed entry, and page count."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    report_date = meta.get("date") or path.name[:10]
    name = meta.get("name") or path.stem
    desc = meta.get("description") or ""
    founder_lane = meta.get("founder_lane") or ""

    # Language line
    lang_m = re.search(r"\*\*Source Language[^:]*:\*\*\s*(.+)", body)
    src_lang = "Multilingual"
    if lang_m:
        raw_l = strip_md(lang_m.group(1))
        src_lang = raw_l.split("→")[0].split("->")[0].strip()
        src_lang = re.sub(r"\s*\([^)]*\)", "", src_lang).strip() or "Multilingual"

    # Primary external URL inside dossier
    ext_urls = [
        clean_url(u)
        for u in URL_RE.findall(body)
        if "focusingpulse.github.io/aflinks" not in u.lower()
    ]
    primary_ext = ext_urls[0] if ext_urls else ""

    # Canonical vault URL for the dossier itself
    canonical_url = f"{BASE_URL}/forge/{path.name}"

    # Extract concise summary + bullet points from Section 1 / Section 4
    sec1_m = re.search(r"##\s*1\..*?\n+(.*?)(?:\n---|\n##\s)", body, re.S)
    summary = strip_md(sec1_m.group(1))[:600] if sec1_m else desc[:600]
    points = []
    for m in re.finditer(r"(?m)^\d+\.\s+\*\*([^*]+)\*\*:?\s*(.+)$", body):
        pt = strip_md(f"{m.group(1)}: {m.group(2)}")[:260]
        points.append(pt)
    if not points and desc:
        points = [desc[:260]]

    # Page estimate matching build_library_feed.py (line 1244): ~3000 chars per translated page
    pages = max(1, round(len(raw) / 3000))

    patents = sorted(set(PATENT_RE.findall(raw)))
    cats, metas = map_taxonomy(founder_lane + ", Bilingual Translation", founder_lane, name + " " + desc, bool(patents))

    preview = (
        f"[Forge Bilingual Primary Study Dossier ({src_lang} -> English); claims belong to the original author.] "
        f"{desc} {summary}"
    )[:1800]

    doc_rec = {
        "filename": path.name,
        "title": name[:220],
        "type": "document",
        "extension": ".md",
        "size_bytes": len(raw.encode("utf-8")),
        "source_url": canonical_url,
        "categories": cats,
        "meta_categories": metas,
        "patent_numbers": patents,
        "primary_person": "",
        "content_preview": preview,
        "last_modified": report_date,
        "source_site": "aetherforce_forge",
        "concepts": [],
    }

    trans_entry = {
        "date": report_date,
        "title": name,
        "domain": founder_lane,
        "source_url": primary_ext or canonical_url,
        "language": src_lang,
        "target_language": "English",
        "file": path.name,
        "content_file": f"forge/{path.name}",
        "excerpt": body[:480].strip(),
        "summary": summary or desc,
        "points": points[:5],
    }
    return doc_rec, trans_entry, pages


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Print what would be ingested without writing files")
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT))
    import index_io

    docs = index_io.load()
    orig_doc_count = len(docs)
    if orig_doc_count < LEGACY_BASELINE["docs"]:
        print(f"ERROR: master index has only {orig_doc_count} docs (< {LEGACY_BASELINE['docs']})", file=sys.stderr)
        return 1

    # Build deduplication sets
    seen_urls: set[str] = set()
    seen_arxiv: set[str] = set()
    existing_patents: set[str] = set()
    for d in docs:
        u = d.get("source_url") or ""
        if u:
            seen_urls.add(norm_url(u))
            ak = arxiv_key(u)
            if ak:
                seen_arxiv.add(ak)
        for p in d.get("patent_numbers") or []:
            if p:
                existing_patents.add(str(p).upper())

    next_id = max((int(d.get("id", 0)) for d in docs), default=0) + 1

    # 1) Collect all Sovereign Hybrid Scout reports (>= 2026-12-26)
    scout_files = sorted(
        p for p in (ROOT / "sources").glob("20*.md")
        if p.name[:10] >= SOVEREIGN_START_DATE and "scout-finds" in p.name
    )
    new_docs: list[dict] = []
    sovereign_finds_entries: list[dict] = []
    new_patents: set[str] = set()

    for sf in scout_files:
        _, candidates, finds_entry = parse_scout_report(sf)
        sovereign_finds_entries.append(finds_entry)
        for cand in candidates:
            nu = norm_url(cand["source_url"])
            ak = arxiv_key(cand["source_url"])
            if nu in seen_urls or (ak and ak in seen_arxiv):
                continue
            seen_urls.add(nu)
            if ak:
                seen_arxiv.add(ak)
            cand["id"] = next_id
            next_id += 1
            for p in cand["patent_numbers"]:
                if p.upper() not in existing_patents:
                    new_patents.add(p.upper())
            new_docs.append(cand)

    # 2) Collect all Sovereign Hybrid Forge dossiers (>= 2026-12-26)
    forge_files = sorted(
        p for p in (ROOT / "forge").glob("20*.md")
        if p.name[:10] >= SOVEREIGN_START_DATE
    )
    sovereign_trans_entries: list[dict] = []
    sovereign_forge_pages = 0

    for ff in forge_files:
        doc_rec, trans_entry, pages = parse_forge_dossier(ff)
        sovereign_trans_entries.append(trans_entry)
        sovereign_forge_pages += pages
        nu = norm_url(doc_rec["source_url"])
        if nu not in seen_urls:
            seen_urls.add(nu)
            doc_rec["id"] = next_id
            next_id += 1
            for p in doc_rec["patent_numbers"]:
                if p.upper() not in existing_patents:
                    new_patents.add(p.upper())
            new_docs.append(doc_rec)

    all_docs = docs + new_docs
    new_total_docs = len(all_docs)
    docs_with_previews = sum(1 for d in all_docs if d.get("content_preview"))

    # Compute truthful translation & pages counts from immutable legacy baseline + sovereign Forge dossiers
    total_translations = LEGACY_BASELINE["translations"] + len(sovereign_trans_entries)
    total_pages_translated = LEGACY_BASELINE["pages_translated"] + sovereign_forge_pages

    # Count distinct patent numbers added since baseline (bounded above legacy baseline)
    # Count sovereign new patents across all docs >= id 2474279
    sovereign_patents: set[str] = set()
    legacy_patents: set[str] = set()
    for d in all_docs:
        did = int(d.get("id", 0))
        for p in d.get("patent_numbers") or []:
            if did <= 2474278:
                legacy_patents.add(str(p).upper())
            else:
                sovereign_patents.add(str(p).upper())
    extra_patents = len(sovereign_patents - legacy_patents)
    total_patents = LEGACY_BASELINE["patents"] + extra_patents

    print(
        f"ingest_scout_forge: scanned {len(scout_files)} Scout reports + {len(forge_files)} Forge dossiers\n"
        f"  master index : {orig_doc_count:,} -> {new_total_docs:,} (+{len(new_docs)} new deduplicated primaries, "
        f"{docs_with_previews:,} with previews)\n"
        f"  translations : {LEGACY_BASELINE['translations']:,} -> {total_translations:,} "
        f"(+{len(sovereign_trans_entries)} Forge bilingual dossiers)\n"
        f"  pages trans. : {LEGACY_BASELINE['pages_translated']:,} -> {total_pages_translated:,} "
        f"(+{sovereign_forge_pages} pages)\n"
        f"  patents      : {LEGACY_BASELINE['patents']:,} -> {total_patents:,} (+{extra_patents} new)"
    )

    if args.dry_run:
        if new_docs:
            print("  sample new docs:")
            for s in new_docs[:5]:
                print(f"    doc:{s['id']} | {s['title'][:75]} | {s['source_url']}")
        return 0

    # 3) Write master index shards ONLY when new docs arrived
    if new_docs:
        index_io.save(all_docs)
        print(f"  wrote index_shards/ ({new_total_docs:,} docs, max_id={all_docs[-1]['id']})")
    else:
        print("  index_shards/ already up to date (0 new URLs)")

    # 4) Update library_feed.json safely (non-regressing, additive merge)
    feed_path = ROOT / "library_feed.json"
    orig_feed_bytes = feed_path.stat().st_size
    feed = json.loads(feed_path.read_text(encoding="utf-8"))

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    feed["generated_at"] = now_iso

    # Merge latest_translations (prepend new Forge dossiers, deduplicated by `file`)
    existing_trans = list(feed.get("latest_translations") or [])
    sov_trans_files = {t["file"] for t in sovereign_trans_entries}
    legacy_trans = [t for t in existing_trans if t.get("file") not in sov_trans_files]
    merged_trans = sorted(sovereign_trans_entries, key=lambda x: (x.get("date", ""), x.get("file", "")), reverse=True) + legacy_trans
    assert len(merged_trans) >= LEGACY_BASELINE["translations"], "Refusing translation list regression"
    feed["latest_translations"] = merged_trans

    # Merge latest_finds (prepend new Sovereign Scout reports, deduplicated by `file`)
    existing_finds = list(feed.get("latest_finds") or [])
    sov_find_files = {f["file"] for f in sovereign_finds_entries}
    legacy_finds = [f for f in existing_finds if f.get("file") not in sov_find_files]
    merged_finds = sorted(sovereign_finds_entries, key=lambda x: (x.get("date", ""), x.get("file", "")), reverse=True) + legacy_finds
    assert len(merged_finds) >= LEGACY_BASELINE["latest_finds_floor"], "Refusing latest_finds regression"
    feed["latest_finds"] = merged_finds

    # Recompute meta_counts from all_docs
    meta_counts: collections.Counter[str] = collections.Counter()
    cat_set: set[str] = set()
    for d in all_docs:
        for mc in d.get("meta_categories") or []:
            if mc:
                meta_counts[mc] += 1
        for c in d.get("categories") or []:
            if c:
                cat_set.add(c)

    lib = feed.setdefault("library", {})
    lib["archive_entries"] = new_total_docs
    lib["aflinks_docs"] = new_total_docs
    lib["translations"] = total_translations
    lib["pages_translated"] = total_pages_translated
    lib["patents"] = total_patents
    lib["categories"] = max(int(lib.get("categories") or 54), len(cat_set))
    lib["meta_categories"] = len(meta_counts)
    lib["meta_counts"] = dict(meta_counts)
    lib["sovereign_ingested_docs"] = new_total_docs - LEGACY_BASELINE["docs"]
    lib["sovereign_forge_dossiers"] = len(sovereign_trans_entries)
    lib["sovereign_forge_pages"] = sovereign_forge_pages
    lib["counter_snapshot"] = {
        "generated_at": now_iso,
        "archive_entries": new_total_docs,
        "aflinks_docs": new_total_docs,
        "translations": total_translations,
        "pages_translated": total_pages_translated,
        "declassified_finds": lib.get("declassified_finds", LEGACY_BASELINE["declassified"]),
        "researchers": lib.get("researchers", LEGACY_BASELINE["researchers"]),
        "patents": total_patents,
        "active_agents": lib.get("active_agents", 15),
        "atsuyskovsky_books": 1,
        "radiesthesia_books": 0,
    }

    feed["daily"] = {
        "as_of": now_iso,
        "baseline": DAILY_BASELINE["ts"],
        "deltas": {
            "docs": new_total_docs - DAILY_BASELINE["docs"],
            "translations": total_translations - DAILY_BASELINE["translations"],
            "pages_translated": total_pages_translated - DAILY_BASELINE["pages_translated"],
            "declassified": int(lib.get("declassified_finds", LEGACY_BASELINE["declassified"])) - DAILY_BASELINE["declassified"],
            "researchers": int(lib.get("researchers", LEGACY_BASELINE["researchers"])) - DAILY_BASELINE["researchers"],
            "patents": total_patents - DAILY_BASELINE["patents"],
        },
    }

    new_feed_raw = json.dumps(feed, indent=2, ensure_ascii=False)
    if len(new_feed_raw.encode("utf-8")) < orig_feed_bytes * 0.95:
        print(
            f"ABORT: library_feed.json would shrink unexpectedly ({orig_feed_bytes:,} -> {len(new_feed_raw):,} bytes)",
            file=sys.stderr,
        )
        return 1
    feed_path.write_text(new_feed_raw, encoding="utf-8")
    print(f"  updated library_feed.json (generated_at={now_iso}, {len(merged_trans)} translations, {len(merged_finds)} find reports)")

    # 5) Update daily_counts.json (append or replace today's UTC date entry)
    dc_path = ROOT / "daily_counts.json"
    daily_rows = json.loads(dc_path.read_text(encoding="utf-8")) if dc_path.is_file() else []
    today_prefix = now_iso[:10]
    today_row = {
        "ts": now_iso,
        "docs": new_total_docs,
        "translations": total_translations,
        "pages_translated": total_pages_translated,
        "declassified": int(lib.get("declassified_finds", LEGACY_BASELINE["declassified"])),
        "researchers": int(lib.get("researchers", LEGACY_BASELINE["researchers"])),
        "patents": total_patents,
    }
    if daily_rows and str(daily_rows[-1].get("ts", "")).startswith(today_prefix):
        daily_rows[-1] = today_row
    else:
        daily_rows.append(today_row)
    dc_path.write_text(json.dumps(daily_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  updated daily_counts.json ({len(daily_rows)} snapshots; latest={today_prefix} docs={new_total_docs:,})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
