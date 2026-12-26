#!/usr/bin/env python3
"""
Watchtower staleness_report — Sovereign Hybrid revision (2026-12-26).

Provenance:
  - Originally ported from Aether-commons-kit/ledger/family.py (Issue 4, 2026-10-30).
  - Revised 2026-11-05 (connector r57 feedback) to stamp run time and input HEAD.
  - Revised 2026-12-26 (Wave 1 Sovereign Hybrid): reads canonical lane definitions,
    cadences, and lifecycles from `fleet/registry.json` when present.
    Paused / completed / retired lanes are reported separately instead of
    generating permanent false reds (per Aether-commons-kit/coordination/lane-registry.md).

Exit code:
  - 0 when all ACTIVE lanes and core site artifacts are within their cadence limits.
  - 1 if any ACTIVE lane or core site artifact is overdue.

Usage:
  python3 watchtower/staleness_report.py [--json] [--include-paused]
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

AF_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = AF_ROOT / "fleet" / "registry.json"

# Core site artifacts monitored independently of fleet lanes:
# (rel_path, timestamp_keys, limit_hours, lifecycle)
ARTIFACT_LANES = {
    "fleet_hud (fleet_hud.json)": ("fleet_hud.json", ["generated_at"], 12, "active"),
    "paradigm_lenses (paradigm_lenses.json)": ("paradigm_lenses.json", ["generated_at", "generated", "updated"], 720, "active"),
    "stats (stats.json — corpus harvest)": ("stats.json", ["generated_at", "updated"], 168, "paused"),
}

# Fallback lanes if fleet/registry.json is absent
FALLBACK_LANES = {
    "scout": ("scout/status.json", ["updated", "last_run", "generated_at"], 24, "active"),
    "forge": ("forge/status.json", ["updated", "last_heartbeat", "last_run"], 24, "active"),
    "navigator": ("navigator/status.json", ["updated", "last_run", "generated_at"], 24, "active"),
    "drunvalo": ("drunvalo/status.json", ["last_run", "updated"], 24, "active"),
    "synthesist": ("synthesist/status.json", ["last_run", "updated"], 168, "active"),
    "paradigm (connector)": ("paradigm/status.json", ["updated", "last_run", "generated_at"], 30, "active"),
    "watchtower": ("watchtower/status.json", ["last_run", "updated"], 30, "active"),
}

TS_KEYS = ["last_run", "updated", "last_heartbeat", "generated_at"]
TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2}))?")


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse_ts(value):
    if not value or isinstance(value, (int, float)):
        return None
    m = TS_RE.search(str(value))
    if not m:
        return None
    sec = int(m.group(3) or 0)
    return dt.datetime(
        int(m.group(1)[0:4]),
        int(m.group(1)[5:7]),
        int(m.group(1)[8:10]),
        int(m.group(2)[0:2]),
        int(m.group(2)[3:5]),
        sec,
        tzinfo=dt.timezone.utc,
    )


def _load_lanes():
    """Return list of (name, rel_path, ts_keys, limit_hours, lifecycle)."""
    lanes = []
    if REGISTRY_PATH.is_file():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8", errors="replace"))
            for item in reg.get("lanes", []):
                st = item.get("status_file")
                if not st:
                    continue
                lanes.append((
                    item["member"],
                    st,
                    TS_KEYS,
                    float(item.get("stale_after_hours", 24)),
                    item.get("lifecycle", "active"),
                ))
        except Exception as e:
            print(f"WARN: failed reading fleet/registry.json ({e}); using fallback", file=sys.stderr)
    if not lanes:
        for name, (rel, keys, lim, life) in FALLBACK_LANES.items():
            lanes.append((name, rel, keys, float(lim), life))
    for name, (rel, keys, lim, life) in ARTIFACT_LANES.items():
        lanes.append((name, rel, keys, float(lim), life))
    return lanes


def _read_ts(rel, keys):
    p = AF_ROOT / rel
    if not p.is_file():
        return None, "file missing"
    try:
        data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        return None, f"unparseable ({e.__class__.__name__})"
    for k in keys:
        ts = _parse_ts(data.get(k))
        if ts:
            return ts, f"{rel}#{k}"
    return None, f"no timestamp key among {keys}"


def evaluate_lanes(now=None):
    now = now if now is not None else _now_utc()
    overdue_active = []
    healthy_active = []
    parked = []
    for name, rel, keys, limit, lifecycle in _load_lanes():
        ts, detail = _read_ts(rel, keys)
        hours = round((now - ts).total_seconds() / 3600.0, 1) if ts else None
        rec = {
            "lane": name,
            "lifecycle": lifecycle,
            "hours": hours,
            "limit_hours": limit,
            "detail": detail,
        }
        if lifecycle in ("paused", "completed", "retired"):
            parked.append(rec)
        elif ts is None or hours > limit:
            overdue_active.append(rec)
        else:
            healthy_active.append(rec)
    return overdue_active, healthy_active, parked


def staleness_report(now=None):
    """Backward-compatible helper returning overdue active lanes as tuples."""
    overdue, _, _ = evaluate_lanes(now=now)
    return [(r["lane"], r["hours"], r["limit_hours"], r["detail"]) for r in overdue]


def _input_freshness():
    try:
        head = subprocess.run(
            ["git", "log", "-1", "--format=%h %ad", "--date=iso"],
            cwd=AF_ROOT, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        return head or "unknown (no git output)"
    except Exception:
        return "unknown (git unavailable)"


def should_run(member, essential=False):
    ledger_path = AF_ROOT.parent / "cron-coordination" / "cron_ledger.json"
    mode = "high"
    if ledger_path.is_file():
        try:
            mode = json.loads(ledger_path.read_text(errors="replace")).get(
                "family_budget", {}
            ).get("mode", "high")
        except Exception:
            pass
    if mode == "low" and not essential:
        return False, f"family budget low; member {member} skipped (non-essential)"
    return True, f"budget {mode}; run allowed"


def main():
    ap = argparse.ArgumentParser(description="Fleet lane staleness report (Watchtower, Sovereign Hybrid)")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    ap.add_argument("--include-paused", action="store_true", help="also print paused/migrating lanes")
    args = ap.parse_args()

    overdue, healthy, parked = evaluate_lanes()
    ok, reason = should_run("watchtower-staleness-report")
    run_at = _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
    head = _input_freshness()

    if args.json:
        print(json.dumps({
            "generated_at": run_at,
            "input_head": head,
            "budget_gate": {"run": ok, "reason": reason},
            "active_healthy": healthy,
            "overdue": overdue,
            "parked": parked,
        }, indent=2))
    else:
        print(f"run: {run_at}")
        print(f"input: AFLinks HEAD {head} — pull --rebase before trusting flags")
        print(f"active lanes: {len(healthy)} healthy, {len(overdue)} overdue (plus {len(parked)} paused/migrating)")
        for r in sorted(overdue, key=lambda x: -(x["hours"] or 1e9)):
            h = "NEVER/UNREADABLE" if r["hours"] is None else f"{r['hours']}h"
            print(f"  OVERDUE  {r['lane']:38s} {h:>14s}  (limit {r['limit_hours']}h)  [{r['detail']}]")
        for r in healthy:
            print(f"  OK       {r['lane']:38s} {r['hours']:>13.1f}h  (limit {r['limit_hours']}h)  [{r['detail']}]")
        if args.include_paused and parked:
            print("paused / migrating / completed lanes (not alerted):")
            for r in parked:
                h = "no status" if r["hours"] is None else f"{r['hours']}h ago"
                print(f"  {r['lifecycle'].upper():8s} {r['lane']:38s} {h:>14s}  [{r['detail']}]")
        print(f"budget gate: {reason}")
    sys.exit(1 if overdue else 0)


if __name__ == "__main__":
    main()
