#!/usr/bin/env python3
"""
endangered_archive_watch.py — Endangered Primary-Source Repository & Wayback Rescue Radar.

Checks live HTTP health and latest Internet Archive Wayback Machine snapshots for
the core independent/frontier-science repositories and rare-archive hosts that
Aetherforce Knowledge Vault preserves and cross-links.

Writes:
  - endangered_archives.json (consumed by library.html & vault_ai_pack.json)
  - fleet/endangered-watch-status.json (consumed by build_fleet_hud.py)

Pure stdlib, polite User-Agent, concurrent probes (~8–12s total), safe for $0 GitHub Actions.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "AetherforceKnowledgeVault/1.0 (+https://focusingpulse.github.io/AFLinks/)"

WATCHLIST = [
    {
        "id": "aetherforce",
        "name": "Aetherforce (Companion Origin)",
        "url": "https://www.aetherforce.energy/",
        "region": "Global / EN",
        "role": "Primary companion community — 550+ curated articles, videos & natural philosophy",
        "priority": "critical",
    },
    {
        "id": "rex-research",
        "name": "Rex Research",
        "url": "https://www.rexresearch.com/",
        "region": "US / Global",
        "role": "Historical patents, suppressed/fringe inventions, primary technical scans",
        "priority": "critical",
    },
    {
        "id": "tuks-nl",
        "name": "tuks.nl Aether Archive",
        "url": "http://www.tuks.nl/pdf/",
        "region": "Netherlands / EU",
        "role": "Eric Dollard, Nikola Tesla, Steinmetz, longitudinal wave & primary PDF mirror",
        "priority": "critical",
    },
    {
        "id": "vixra",
        "name": "viXra Preprint Archive",
        "url": "https://vixra.org/",
        "region": "Global",
        "role": "Open independent physics & alternative cosmology preprints (6,900+ vault entries)",
        "priority": "high",
    },
    {
        "id": "borderland-sciences",
        "name": "Borderland Sciences Research Foundation",
        "url": "https://borderlandsciences.org/",
        "region": "US",
        "role": "Classic BSRF journals, Gerry Vassilatos, radionics, Lakhovsky & etheric archives",
        "priority": "high",
    },
    {
        "id": "trinitas-ru",
        "name": "Academy of Trinitarianism (trinitas.ru)",
        "url": "https://www.trinitas.ru/",
        "region": "Russia / RU",
        "role": "Russian-language golden-section, torsion, morphogenesis & Stakhov monographs",
        "priority": "high",
    },
    {
        "id": "cyberleninka-ru",
        "name": "CyberLeninka Open Science",
        "url": "https://cyberleninka.ru/",
        "region": "Russia / RU",
        "role": "Open-access Russian academic journals, biophysics, Kozyrev & Shnoll papers",
        "priority": "high",
    },
    {
        "id": "i-sis-uk",
        "name": "Institute of Science in Society (i-sis.org.uk)",
        "url": "https://www.i-sis.org.uk/",
        "region": "UK",
        "role": "Mae-Wan Ho quantum coherence, liquid-crystalline water & organismic biology archive",
        "priority": "endangered",
    },
    {
        "id": "padrak-ine",
        "name": "Institute for New Energy (padrak.com/ine)",
        "url": "http://www.padrak.com/ine/",
        "region": "US",
        "role": "1990s–2000s New Energy News, LENR & overunity conference proceedings",
        "priority": "endangered",
    },
    {
        "id": "ether-sciences-fr",
        "name": "Ether Sciences (ether.sciences.free.fr)",
        "url": "http://ether.sciences.free.fr/",
        "region": "France / FR",
        "role": "French-language aether hydrodynamics, Allais & non-relativistic physics papers",
        "priority": "endangered",
    },
    {
        "id": "borderlands-de",
        "name": "Borderlands.de Archive",
        "url": "http://www.borderlands.de/",
        "region": "Germany / DE",
        "role": "German frontier-science, Schauberger, Reich & subtle-energy articles",
        "priority": "endangered",
    },
    {
        "id": "newphysics-se",
        "name": "NewPhysics.se",
        "url": "http://www.newphysics.se/",
        "region": "Sweden / SE",
        "role": "Nordic independent electrodynamics & classical alternative physics essays",
        "priority": "endangered",
    },
    {
        "id": "merlib",
        "name": "Merlib (merlib.lackluster.org)",
        "url": "http://merlib.lackluster.org/",
        "region": "Global",
        "role": "Mirrored alternative-energy & Keely/Tesla historical technical repository",
        "priority": "endangered",
    },
    {
        "id": "magneticenergy-org",
        "name": "MagneticEnergy.org",
        "url": "http://www.magneticenergy.org/",
        "region": "Global",
        "role": "Howard Johnson, permanent-magnet motor patents & replication notes",
        "priority": "endangered",
    },
]


def probe_live(url: str) -> dict:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                code = resp.getcode() or 200
                final_url = resp.geturl()
                return {
                    "http_status": code,
                    "final_url": final_url,
                    "live_state": "alive" if 200 <= code < 400 else "degraded",
                    "error": "",
                }
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 501):
                continue
            return {
                "http_status": e.code,
                "final_url": url,
                "live_state": "degraded" if e.code in (403, 429, 503) else "endangered_down",
                "error": f"HTTP {e.code}",
            }
        except Exception as e:
            if method == "HEAD":
                continue
            return {
                "http_status": 0,
                "final_url": url,
                "live_state": "endangered_down",
                "error": str(e)[:120],
            }
    return {"http_status": 0, "final_url": url, "live_state": "endangered_down", "error": "unreachable"}


def probe_wayback(url: str) -> dict:
    api = "https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")
    req = urllib.request.Request(api, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        snap = (data.get("archived_snapshots") or {}).get("closest") or {}
        if snap.get("available") and snap.get("url"):
            ts = str(snap.get("timestamp") or "")
            iso = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if len(ts) >= 8 else ""
            wb_url = str(snap["url"]).replace("http://web.archive.org/", "https://web.archive.org/")
            return {
                "available": True,
                "timestamp": ts,
                "snapshot_date": iso,
                "url": wb_url,
            }
    except Exception:
        pass
    return {
        "available": False,
        "timestamp": "",
        "snapshot_date": "",
        "url": f"https://web.archive.org/web/*/{url}",
    }


def check_site(item: dict) -> dict:
    live = probe_live(item["url"])
    wb = probe_wayback(item["url"])
    return {
        **item,
        **live,
        "wayback": wb,
    }


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(check_site, WATCHLIST):
            results.append(res)

    alive = sum(1 for r in results if r["live_state"] == "alive")
    degraded = sum(1 for r in results if r["live_state"] == "degraded")
    down = sum(1 for r in results if r["live_state"] == "endangered_down")
    wayback_backed = sum(1 for r in results if (r.get("wayback") or {}).get("available"))

    payload = {
        "schema": "endangered-archives-radar-v1",
        "generated_at": now,
        "summary": {
            "total_monitored": len(results),
            "alive": alive,
            "degraded": degraded,
            "endangered_down": down,
            "wayback_verified": wayback_backed,
        },
        "hosts": results,
    }
    out_path = ROOT / "endangered_archives.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status_obj = {
        "member": "endangered-radar",
        "runner": "github-actions",
        "last_run": now,
        "status": "ok",
        "summary": f"{alive}/{len(results)} hosts alive · {degraded} degraded · {down} down · {wayback_backed}/{len(results)} Wayback snapshots verified",
        "metrics": payload["summary"],
    }
    (ROOT / "fleet" / "endangered-watch-status.json").write_text(
        json.dumps(status_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"endangered_archives.json written ({out_path.stat().st_size:,} B) · {status_obj['summary']}")
    for r in results:
        wb_d = r["wayback"].get("snapshot_date") or "search-link"
        print(f"  [{r['live_state']:15s}] HTTP {r['http_status']:3d} | WB {wb_d:11s} | {r['name']} ({r['url']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
