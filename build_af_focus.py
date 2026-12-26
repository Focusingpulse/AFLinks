#!/usr/bin/env python3
"""
build_af_focus.py — the founding group's focus map.

Reads af_catalog.json (all 534 Aetherforce posts with dates, from the
founding group's own publishing history) and scores each of the vault's
24 meta-lenses + 44 subjects by how central it is to what Aetherforce
actually publishes. Writes af_focus.json consumed by index.html to:
  - order the Key Chest dial by founding-group focus (not raw doc count)
  - light gold stars on the lanes the founding group actually publishes in
  - add a "Founders' Focus" spin button (top focus lane)

Method: title + category keyword matching. Each lens/subject has a
vocabulary of terms drawn from the vault's own seam data + AF's own
category names. Count = number of AF posts (of 534) whose title or
categories match. Transparent, data-driven, rebuildable.
"""
import datetime, json, re, os
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__))

catalog = json.load(open(os.path.join(ROOT, "af_catalog.json"), encoding="utf-8"))

# --- vault taxonomy (24 lenses, from the feed seam) ---
feed = json.load(open(os.path.join(ROOT, "library_feed.json"), encoding="utf-8"))
lenses = list(feed["seam"]["category_index"].keys())
seam = feed["seam"]

# lens vocabularies: lens -> list of sub-category names
lens_vocab = {}
for lens in lenses:
    lens_vocab[lens] = seam.get("meta_cats", {}).get(lens, [])

# --- AF category names (prefer fresh synced af_cats.json, fallback to WP API) ---
cats = {}
cats_file = os.path.join(ROOT, "af_cats.json")
if os.path.isfile(cats_file):
    try:
        raw_c = json.load(open(cats_file, encoding="utf-8"))
        cats = {int(k): v for k, v in raw_c.items() if str(k).isdigit()}
    except Exception:
        cats = {}
if not cats:
    try:
        import urllib.request
        for page in (1, 2):
            url = f"https://www.aetherforce.energy/wp-json/wp/v2/categories?per_page=100&page={page}&_fields=id,name,count"
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'}), timeout=30) as r:
                for c in json.load(r):
                    cats[c['id']] = c['name']
    except Exception as e:
        print("warn: could not fetch AF categories:", e)

cat_name = lambda cid: cats.get(cid, '')

# --- lens & subject scoring (clean, non-polluted vocabularies) ---
def norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip()

# Exact AF category names & distinctive whole-word/phrase title cues per lens
LENS_RULES = {
    "Aether, Light & Electricity": {
        "cats": {"Aether Physics", "Ethers", "Counterspace", "Radiant Energy", "Magnetism", "Tesla", "Walter Russell", "Gerry Vassilatos", "Michael Theroux", "Eric Dollard", "Electrobiology", "Electrical Science", "Light", "Life Force", "Aether"},
        "phrases": ["aether", "ether", "ethers", "counterspace", "radiant energy", "tesla", "dollard", "steinmetz", "vassilatos", "walter russell", "electromagnet", "dielectric", "magnetism", "longitudinal", "free energy"],
    },
    "Biological & Morphogenetic Science": {
        "cats": {"Biology", "Electrobiology", "Formative Forces", "Goethean Morphology", "Consciousness", "Life Force", "Morphic & Bio-Fields", "Orgonomy", "Health", "Medicine", "Bio-Architecture"},
        "phrases": ["morphogen", "formative force", "biology", "biological", "electrobiology", "bio-field", "biofield", "living organism", "orgone", "reich", "cell", "dna", "life force", "living whole", "tree buds"],
    },
    "Challenges to the Standard Model": {
        "cats": {"Borderland Research", "Fallacies of Standard Model", "Michael Theroux", "Electric Universe", "Alternative Physics", "Philosophy of Science"},
        "phrases": ["standard model", "borderland", "einstein", "relativity", "bacon and modern science", "spirit-matter", "spirit matter", "suppressed", "heresy", "orthodoxy", "reductionis", "paradigm", "fallac"],
    },
    "Goethean & Anthroposophical Science": {
        "cats": {"Goethe", "Goethean Science", "Goethean Morphology", "Formative Forces", "Anthroposophy", "Rudolf Steiner", "George Adams", "Olive Whicher", "Ernst Lehrs", "Lawrence Edwards"},
        "phrases": ["goethe", "goethean", "anthroposoph", "rudolf steiner", "steiner", "formative forces", "george adams", "olive whicher", "ernst lehrs", "lawrence edwards", "threefold", "etheric"],
    },
    "Sacred & Projective Geometry": {
        "cats": {"Geometry", "Projective Geometry", "Sacred Geometry", "Walter Russell", "Shape Power", "BioGeometry"},
        "phrases": ["projective geometry", "sacred geometry", "geometry", "geometric", "counterspace", "vortex", "torus", "platonic", "golden ratio", "fibonacci", "biogeometry"],
    },
    "Radionics, Radiesthesia & Shape Power": {
        "cats": {"Radionics", "Radiesthesia", "Shape Power", "Psychotronics", "Psionics", "BioGeometry", "Orgonomy"},
        "phrases": ["radionic", "radiesthesia", "shape power", "psionic", "hieronymus", "dowsing", "pendulum", "psychotronic", "biogeometry", "subtle energy"],
    },
    "Plasma, Torsion & Cosmology": {
        "cats": {"Electric Universe", "Torsion", "Vortex Science", "Cosmology", "Plasma", "Solar Science", "Dewey Larson"},
        "phrases": ["plasma", "torsion", "electric universe", "cosmolog", "galaxies", "pulsars", "black holes", "kozyrev", "reciprocal system", "dewey larson", "velikovsky", "astrophys"],
    },
    "Transhumanism & Psychotronic Warfare": {
        "cats": {"Psychotronics", "Transhumanism", "Mind Control", "EMF"},
        "phrases": ["transhuman", "psychotronic", "mind control", "mkultra", "emf", "5g", "surveillance", "weaponiz", "technocra", "cybernetic"],
    },
    "Energy & Transportation": {
        "cats": {"Radiant Energy", "Tesla", "Counterspace", "Free Energy", "Magnetism", "Alternative Energy", "Anti-Gravity", "Propulsion"},
        "phrases": ["radiant energy", "free energy", "overunity", "zero point", "antigravity", "anti-gravity", "propulsion", "motor", "generator", "bedini", "schauberger", "keely", "implosion"],
    },
    "Water Structure & Memory": {
        "cats": {"Water", "Vortex Science", "Schauberger"},
        "phrases": ["water", "schauberger", "vortex", "implosion", "structured water", "exclusion zone", "pollack", "emoto", "benveniste", "homeopath", "aquatic"],
    },
    "Optics & Colour Therapy": {
        "cats": {"Light", "Optics", "Colour", "Color", "Goethean Optics"},
        "phrases": ["colour", "color", "optics", "optical", "light and darkness", "darkness and colour", "spectrum", "prism", "chromotherapy", "visual ray", "goethe"],
    },
    "Material Sciences & Alchemy": {
        "cats": {"Alchemy - Transmutation", "Alchemy", "ORMES", "Transmutation", "Crystallography", "Meta-Materials"},
        "phrases": ["alchemy", "alchemical", "transmutation", "ormus", "ormes", "monoatomic", "crystal", "marcel vogel", "meta-material", "metamaterial", "lenr", "cold fusion", "kervran"],
    },
    "Harmonics, Rhythms & Cycles": {
        "cats": {"Harmonics", "Cymatics", "Wave Mechanics", "Sympathetic Vibratory Physics", "Sound", "Music"},
        "phrases": ["harmonic", "rhythm", "cycle", "cymatic", "vibratory", "keely", "wave mechanics", "resonance", "acoustic", "sound", "music", "frequency", "turbulence"],
    },
    "Weather & Geo-Engineering": {
        "cats": {"Weather", "Weather Engineering", "Climate", "Geo-Engineering"},
        "phrases": ["weather", "cloudbust", "geo-engineer", "geoengineer", "rainmaking", "atmospher", "orgone", "haarp", "climate"],
    },
    "Regenerative Agriculture": {
        "cats": {"Agriculture", "Ancient Agriculture", "Biodynamic", "Electroculture", "Soil"},
        "phrases": ["agriculture", "biodynamic", "pfeiffer", "electroculture", "paramagnetic", "soil", "farming", "compost", "callahan"],
    },
    "Rudolf Steiner & Anthroposophy": {
        "cats": {"Rudolf Steiner", "Anthroposophy"},
        "phrases": ["rudolf steiner", "steiner", "anthroposoph"],
    },
}

post_records = []
for p in catalog:
    p_cats = {cat_name(cid) for cid in p.get("cats", []) if cid in cats}
    p_text = " " + norm(p.get("title", "")) + " " + " ".join(norm(c) for c in p_cats) + " "
    post_records.append((p_cats, p_text))

def matches_phrase(text: str, phrase: str) -> bool:
    ph = norm(phrase)
    if not ph:
        return False
    return bool(re.search(r'(?<!\w)' + re.escape(ph), text))

lens_scores = {}
for lens in lenses:
    rule = LENS_RULES.get(lens)
    if not rule:
        lens_scores[lens] = 0
        continue
    rcats = {c.lower() for c in rule.get("cats", set())}
    rphrases = rule.get("phrases", [])
    cnt = 0
    for p_cats, p_text in post_records:
        if any(c.lower() in rcats for c in p_cats) or any(matches_phrase(p_text, ph) for ph in rphrases):
            cnt += 1
    lens_scores[lens] = cnt

# --- score per unique subject (sub-category) ---
unique_subs = sorted({sub for lens in lenses for sub in lens_vocab.get(lens, [])})
sub_scores = Counter()
for sub in unique_subs:
    parts = [norm(x) for x in re.split(r'[/&,-]+', sub) if len(norm(x)) > 2]
    if not parts:
        continue
    cnt = 0
    for p_cats, p_text in post_records:
        if any(matches_phrase(p_text, part) for part in parts):
            cnt += 1
    if cnt:
        sub_scores[sub] = cnt

dates = sorted(str(p.get("date") or "")[:10] for p in catalog if p.get("date"))
d_range = [dates[0], dates[-1]] if dates else []

# --- output ---
focus = {
    "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "source": f"af_catalog.json — {len(catalog)} live Aetherforce posts ({d_range[0][:4] if d_range else ''}–{d_range[-1][:4] if d_range else ''}) scored by AF categories + title keywords",
    "total_af_posts": len(catalog),
    "date_range": d_range,
    "lenses": {
        l: {
            "af_posts": lens_scores.get(l, 0),
            "pct": round(100.0 * lens_scores.get(l, 0) / max(1, len(catalog)), 1),
        }
        for l in sorted(lens_scores, key=lambda x: -lens_scores[x])
    },
    "subjects": {k: v for k, v in sub_scores.most_common()},
    "top_af_categories": [],
}
try:
    focus["top_af_categories"] = [{"name": n, "posts": c} for n, c in Counter(cat_name(cid) for p in catalog for cid in p.get("cats", []) if cid in cats).most_common(20)]
except Exception:
    pass

json.dump(focus, open(os.path.join(ROOT, "af_focus.json"), "w"), indent=1)
print("af_focus.json written")
print("\n=== LENS FOCUS (AF founding group's publishing focus) ===")
for lens, cnt in sorted(lens_scores.items(), key=lambda x: -x[1])[:24]:
    bar = "#" * (cnt // 8)
    print(f"  {cnt:3d} {bar:7s} {lens}")
print("\n=== TOP SUBJECTS ===")
for sub, cnt in sub_scores.most_common(20):
    print(f"  {cnt:3d}  {sub}")
