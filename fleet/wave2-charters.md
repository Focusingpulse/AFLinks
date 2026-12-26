# Sovereign Hybrid Fleet — Wave 2 Operating Charters

**Effective:** 2026-12-26  
**Architecture:** Zero-vendor-lock-in Sovereign Hybrid  
- **Layer 1 ($0 Mechanical Backbone — GitHub Actions):** `vault-heartbeat` (every 6h), `clobber-guardian` (hourly + every push), `link-audit` (weekly Sun 03:30 UTC).
- **Layer 2 (High-Judgment Reasoning Fleet — Antigravity Scheduled Agents):** Staggered UTC windows so writers never collide on shared files (`family_ledger.json`, `database/`, `synthesis/`).

---

## Staggered Schedule Matrix (Zero-Collision Design)

| Lane | Member ID | Runner | Schedule (UTC) | Stale Limit | Exclusive Write Surface |
|---|---|---|---|---|---|
| **The Heartbeat** | `vault-heartbeat` | GitHub Actions ($0) | `17 */6 * * *` + lane push | 12h | `fleet_hud.json`, `paradigm_lenses.json`, `synthesis/synthesis_index.json`, `fleet/heartbeat-status.json` |
| **The Guardian** | `clobber-guardian` | GitHub Actions ($0) | `23 * * * *` + push to main | 6h | restore-only on mass-deletion alarm |
| **Link & Host Audit** | `link-audit` | GitHub Actions ($0) | `30 3 * * 0` (Sun) | 192h | `link_audit_report.md`, `fleet/link-audit-status.json` |
| **Multilingual Scout** | `scout` | Antigravity Scheduled | `0 14 * * *` (Daily 14:00Z) | 36h | `sources/YYYY-MM-DD-scout-finds*.md`, `scout/status.json`, `scout/ACTIVITY.md`, `family_ledger.json` (upgrade_bank) |
| **Scribe / Forge QC** | `translation-qc` | Antigravity Scheduled | `30 6 * * 1,3,5` (Mon/Wed/Fri 06:30Z) | 72h | `forge/status.json`, `forge/ACTIVITY.md`, `forge/` reports & additive translation summaries |
| **The Connector** | `paradigm` | Antigravity Scheduled | `0 13 * * 2,4,6` (Tue/Thu/Sat 13:00Z) | 72h | `paradigm/YYYY-MM-DD-*.md`, `paradigm/status.json`, `paradigm/ACTIVITY.md`, `synthesis/death-certificates/` |
| **Watchtower & Custodians** | `watchtower`, `legal-watch`, `takedown-watch` | Antigravity Scheduled | `0 16 * * 5` (Fri 16:00Z) | 192h | `watchtower/YYYY-MM-DD-fleet-blind-spots-issue-*.md`, `watchtower/status.json`, `watchtower/ACTIVITY.md`, `legal-watch/status.json`, `takedown-watch/status.json` |

---

## Universal Safety Rules (Every Lane, Every Run)
1. **Pull before reading:** `git pull --rebase origin main` before inspecting any state.
2. **File-count gate:** Verify `git ls-files | wc -l >= 40000` before staging or committing. Never use `git add -A`.
3. **Zero fabricated links or citations:** Every external URL must be retrieved via live search/HTTP check during the run, with explicit provenance labeling (*mirrored/linked third-party primary source; claims belong to the original author*).
4. **Additive only:** Never overwrite originals with translations; never delete existing `upgrade_bank` items or database rows.
5. **Heartbeat auto-cascade:** Pushing any allowlisted lane file to `main` automatically triggers `.github/workflows/vault-heartbeat.yml` to refresh `fleet_hud.json` and `synthesis/synthesis_index.json` within minutes.
