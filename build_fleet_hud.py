#!/usr/bin/env python3
"""
build_fleet_hud.py — lightweight, stamps-aware Sovereign Hybrid Fleet HUD builder.

Reads ONLY public-repo sources (zero dependency on Letta's private living-library
or cron-coordination mounts):
  1. fleet/registry.json          — canonical roster, cadences, lifecycles, write paths
  2. <lane>/status.json           — per-lane public status heartbeats
  3. <lane>/ACTIVITY.md           — per-lane public activity logs
  4. stats.json                   — archive counts
  5. paradigm_lenses.json         — paradigm map coverage + freshness
  6. synthesis/synthesis_index.json — fleet briefings count + newest date
  7. library_feed.json (read-only fallback for legacy Letta timestamps & prior activity)

Writes:
  - fleet_hud.json (~25 KB) consumed live by library.html and index.html
  - Optionally (--sync-feed) updates ONLY agents, activity_log, library.active_agents,
    and generated_at inside library_feed.json with strict non-regression guards.

Design invariants (from Aether-commons-kit/coordination/failure-modes.md & AGENTS.md):
  - Never paint a dead lane green: freshness is computed from cadence (`stale_after_hours`).
  - Paused / migrating / completed / retired lanes render honestly without false reds
    or fake greens.
  - Every output carries provenance stamps (`generated_at`, `input_head`, `tracked_files`).
  - Never swallow critical errors silently; abort if safety floors are breached.

Usage:
  python3 build_fleet_hud.py [--sync-feed] [--check]
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = ROOT / "fleet" / "registry.json"
OUT_PATH = ROOT / "fleet_hud.json"
FEED_PATH = ROOT / "library_feed.json"

TS_KEYS = ("last_run", "updated", "last_heartbeat", "generated_at", "timestamp")
TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2}))?")


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso_utc(d: dt.datetime | None = None) -> str:
    return (d or now_utc()).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        print(f"WARN: failed to parse {path.relative_to(ROOT)}: {e}", file=sys.stderr)
        return default


def parse_ts(val) -> dt.datetime | None:
    if not val or isinstance(val, (int, float)):
        return None
    m = TS_RE.search(str(val))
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


def pick_freshest_ts(*values) -> tuple[str | None, dt.datetime | None]:
    best_dt = None
    best_str = None
    for v in values:
        parsed = parse_ts(v)
        if parsed and (best_dt is None or parsed > best_dt):
            best_dt = parsed
            best_str = parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
    return best_str, best_dt


def extract_status_fields(data: dict) -> dict:
    if not isinstance(data, dict):
        return {}
    ts_str, _ = pick_freshest_ts(*(data.get(k) for k in TS_KEYS))
    status = data.get("last_status") or data.get("status")
    summary = data.get("last_summary") or data.get("summary") or ""
    if not summary and isinstance(data.get("last_details"), dict):
        summary = data["last_details"].get("verdict") or ""
    return {
        "last_run": ts_str,
        "last_status": status,
        "last_summary": str(summary).strip(),
    }


def git_provenance() -> tuple[str, int]:
    head = "unknown"
    tracked = 0
    try:
        r = subprocess.run(
            ["git", "log", "-1", "--format=%h %ad", "--date=iso"],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        )
        if r.returncode == 0 and r.stdout.strip():
            head = r.stdout.strip()
    except Exception:
        pass
    try:
        r = subprocess.run(
            ["git", "ls-files"],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        if r.returncode == 0:
            tracked = sum(1 for line in r.stdout.splitlines() if line)
    except Exception:
        pass
    return head, tracked


def parse_activity_md(path: Path) -> list[dict]:
    """Parse fleet ACTIVITY.md in the site's canonical format."""
    if not path.is_file():
        return []
    entries = []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    current_date = None
    for line in raw.splitlines():
        s = line.strip()
        dm = re.match(r"^##\s+(\d{4}-\d{2}-\d{2})\b", s)
        if dm:
            current_date = dm.group(1)
            continue
        em = re.match(r"^###\s+(.+?)\s+[—–-]\s+(\d{2}:\d{2})(?::\d{2})?\s*UTC\b", s)
        if em and current_date:
            entries.append({
                "date": current_date,
                "time": em.group(2),
                "agent": em.group(1).strip(),
                "summary": "",
            })
            continue
        # Alternate format used by watchtower/paradigm: "### 2026-11-06 16:05 UTC — Watchtower"
        em2 = re.match(r"^###\s+(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2})?\s*Z?\s*(?:UTC)?\s*[—–-]\s*(.+)$", s)
        if em2:
            current_date = em2.group(1)
            entries.append({
                "date": em2.group(1),
                "time": em2.group(2),
                "agent": em2.group(3).strip(),
                "summary": "",
            })
            continue
        if entries and current_date and not entries[-1]["summary"]:
            sm = re.match(r"^\*\*\+?([\d.,]+)\s*([^*]+?)\*\*\s*[—–-]?\s*(.*)$", s)
            if sm:
                tail = sm.group(3).strip()
                entries[-1]["summary"] = f"+{sm.group(1)} {sm.group(2).strip()}" + (f" — {tail}" if tail else "")
            elif s and not s.startswith(("-", ">", "#", "---", "|", "```")):
                entries[-1]["summary"] = s[:220]
    cleaned = []
    for e in entries:
        if not e["summary"]:
            continue
        txt = re.sub(r"`([^`]+)`", r"\1", e["summary"])
        txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
        txt = re.sub(r"\*\*([^*]+)\*\*", r"\1", txt)
        e["summary"] = txt.strip()[:240]
        cleaned.append(e)
    return cleaned


def compute_health(lifecycle: str, last_dt: dt.datetime | None, stale_after_h: float, now: dt.datetime) -> tuple[str, float | None]:
    age_h = round((now - last_dt).total_seconds() / 3600.0, 1) if last_dt else None
    if lifecycle == "completed":
        return "completed", age_h
    if lifecycle == "retired":
        return "retired", age_h
    if lifecycle == "paused":
        return "paused", age_h
    if last_dt is None:
        return "awaiting", None
    if age_h <= stale_after_h:
        return "live", age_h
    if age_h <= stale_after_h * 2.0:
        return "aging", age_h
    return "stale", age_h


def build_hud(now: dt.datetime | None = None) -> dict:
    now = now or now_utc()
    registry = load_json(REGISTRY_PATH)
    if not registry or not registry.get("lanes"):
        raise RuntimeError(f"Missing or empty fleet registry: {REGISTRY_PATH}")

    prev_feed = load_json(FEED_PATH, {}) or {}
    prev_agents_by_member = {
        a.get("member"): a
        for a in (prev_feed.get("agents") or [])
        if isinstance(a, dict) and a.get("member")
    }

    agents_out = []
    local_activity = []

    for lane in registry["lanes"]:
        member = lane["member"]
        lifecycle = lane.get("lifecycle", "active")
        stale_after_h = float(lane.get("stale_after_hours", 24))

        st_fields = {}
        st_rel = lane.get("status_file")
        if st_rel:
            st_data = load_json(ROOT / st_rel, {})
            st_fields = extract_status_fields(st_data)

        prev_a = prev_agents_by_member.get(member, {})
        last_run_str, last_dt = pick_freshest_ts(st_fields.get("last_run"), prev_a.get("last_run"))

        # Pick summary/status from whichever source supplied the freshest timestamp
        st_dt = parse_ts(st_fields.get("last_run"))
        pr_dt = parse_ts(prev_a.get("last_run"))
        use_status_file = bool(st_fields.get("last_run")) and (pr_dt is None or (st_dt and st_dt >= pr_dt))

        last_status = (st_fields.get("last_status") if use_status_file else prev_a.get("last_status")) or st_fields.get("last_status") or prev_a.get("last_status")
        last_summary = (st_fields.get("last_summary") if use_status_file else prev_a.get("last_summary")) or st_fields.get("last_summary") or prev_a.get("last_summary") or ""

        health, age_h = compute_health(lifecycle, last_dt, stale_after_h, now)

        agents_out.append({
            "member": member,
            "name": lane["name"],
            "real_name": lane["real_name"],
            "icon": lane.get("icon", "⚙"),
            "group": lane.get("group", "general"),
            "runner": lane.get("runner", "unknown"),
            "runner_label": lane.get("runner_label", ""),
            "lifecycle": lifecycle,
            "schedule": lane.get("schedule", ""),
            "stale_after_hours": stale_after_h,
            "writes_to": lane.get("writes_to", []),
            "mission": lane.get("mission", ""),
            "last_run": last_run_str,
            "last_status": last_status,
            "last_summary": last_summary[:500],
            "health": health,
            "age_hours": age_h,
        })

        act_rel = lane.get("activity_file")
        if act_rel:
            local_activity.extend(parse_activity_md(ROOT / act_rel))

    # Merge activity logs: public lane logs + previous feed entries (deduped, newest first)
    seen_keys = set()
    merged_activity = []
    for e in local_activity + list(prev_feed.get("activity_log") or []):
        if not isinstance(e, dict) or not e.get("date") or not e.get("summary"):
            continue
        key = (e.get("date", ""), e.get("time", ""), e.get("agent", "").lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        merged_activity.append({
            "date": e.get("date", ""),
            "time": e.get("time", "00:00"),
            "agent": e.get("agent", ""),
            "summary": str(e.get("summary", ""))[:240],
        })
    merged_activity.sort(key=lambda e: (e["date"], e["time"], e["agent"]), reverse=True)
    merged_activity = merged_activity[:60]

    # Summary counts
    counts = {k: 0 for k in ("live", "aging", "stale", "paused", "completed", "awaiting", "retired")}
    for a in agents_out:
        h = a["health"]
        counts[h] = counts.get(h, 0) + 1

    # Vault pulse metadata
    stats = load_json(ROOT / "stats.json", {}) or {}
    lenses = load_json(ROOT / "paradigm_lenses.json", {}) or {}
    synth_idx = load_json(ROOT / "synthesis" / "synthesis_index.json", []) or []
    head, tracked = git_provenance()

    hud = {
        "schema_version": 2,
        "architecture": registry.get("architecture", "sovereign-hybrid"),
        "generated_at": iso_utc(now),
        "input_head": head,
        "tracked_files": tracked,
        "summary": {
            "total_lanes": len(agents_out),
            "active_configured": sum(1 for a in agents_out if a["lifecycle"] == "active"),
            **counts,
        },
        "vault_pulse": {
            "docs": stats.get("docs"),
            "docs_with_previews": stats.get("docs_with_previews"),
            "researchers": stats.get("researchers"),
            "patents": stats.get("patents"),
            "translations": stats.get("translations"),
            "pages_translated": stats.get("pages_translated"),
            "declassified": (prev_feed.get("library") or {}).get("declassified_finds"),
            "paradigm_lenses_docs": lenses.get("archive_docs"),
            "paradigm_lenses_generated_at": lenses.get("generated_at"),
            "briefings_count": len(synth_idx) if isinstance(synth_idx, list) else 0,
            "newest_briefing_date": synth_idx[0].get("date") if (isinstance(synth_idx, list) and synth_idx) else None,
        },
        "agents": agents_out,
        "activity_log": merged_activity,
    }
    return hud


def sync_library_feed(hud: dict) -> None:
    """Safely overlay ONLY agents, activity_log, active_agents, and generated_at onto
    library_feed.json without ever risking degradation of seam/translations/finds/yard."""
    if not FEED_PATH.is_file():
        raise RuntimeError("library_feed.json missing — refusing to create degraded feed")
    orig_bytes = FEED_PATH.stat().st_size
    feed = json.loads(FEED_PATH.read_text(encoding="utf-8"))

    # Capture pre-overlay floors for hard verification
    floors = {
        "latest_translations": len(feed.get("latest_translations") or []),
        "latest_finds": len(feed.get("latest_finds") or []),
        "declassified": len(feed.get("declassified") or []),
        "quests": len((feed.get("practical") or {}).get("quests") or []),
        "seam_keys": len(feed.get("seam") or {}),
    }

    feed["generated_at"] = hud["generated_at"]
    feed["agents"] = hud["agents"]
    if len(hud["activity_log"]) >= len(feed.get("activity_log") or []):
        feed["activity_log"] = hud["activity_log"]
    feed.setdefault("library", {})["active_agents"] = hud["summary"]["live"] + hud["summary"]["aging"]
    feed["library"]["total_lanes"] = hud["summary"]["total_lanes"]

    serialized = json.dumps(feed, ensure_ascii=False, separators=(",", ":"))
    new_bytes = len(serialized.encode("utf-8"))

    # Strict AGENTS.md anti-regression guard
    if new_bytes < orig_bytes * 0.95:
        raise RuntimeError(
            f"ABORT: library_feed.json would shrink {orig_bytes:,} -> {new_bytes:,} bytes (>5% drop)"
        )
    assert len(feed.get("latest_translations") or []) == floors["latest_translations"]
    assert len(feed.get("latest_finds") or []) == floors["latest_finds"]
    assert len(feed.get("declassified") or []) == floors["declassified"]
    assert len((feed.get("practical") or {}).get("quests") or []) == floors["quests"]
    assert len(feed.get("seam") or {}) == floors["seam_keys"]

    tmp = FEED_PATH.with_suffix(".json.tmp")
    tmp.write_text(serialized, encoding="utf-8")
    tmp.replace(FEED_PATH)
    print(f"library_feed.json safely overlaid ({orig_bytes:,} -> {new_bytes:,} bytes, 0 regressions)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build lightweight Sovereign Hybrid Fleet HUD (fleet_hud.json)")
    ap.add_argument("--sync-feed", action="store_true", help="Also safely overlay HUD fields into library_feed.json")
    ap.add_argument("--check", action="store_true", help="Exit 1 if any ACTIVE lane is stale")
    args = ap.parse_args()

    hud = build_hud()
    OUT_PATH.write_text(json.dumps(hud, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    s = hud["summary"]
    vp = hud["vault_pulse"]
    print(
        f"fleet_hud.json written ({OUT_PATH.stat().st_size:,} B) · "
        f"{s['total_lanes']} lanes: {s['live']} live, {s['aging']} aging, "
        f"{s['stale']} stale, {s['paused']} paused, {s['completed']} completed, {s['awaiting']} awaiting"
    )
    print(
        f"vault pulse: {vp['docs']} docs · lenses={vp['paradigm_lenses_docs']} ({vp['paradigm_lenses_generated_at']}) · "
        f"briefings={vp['briefings_count']} (newest {vp['newest_briefing_date']}) · head={hud['input_head']}"
    )

    if args.sync_feed:
        sync_library_feed(hud)

    if args.check and s["stale"] > 0:
        stale_names = [a["member"] for a in hud["agents"] if a["health"] == "stale"]
        print(f"STALE ACTIVE LANES: {', '.join(stale_names)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
