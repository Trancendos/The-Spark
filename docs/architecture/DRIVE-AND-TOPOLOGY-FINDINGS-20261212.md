# Drive consolidation, topology map and repo-estate findings (2026-12-12, DRAFT)

Document DOC-ARCH-FIND-20261212 v0.1.0. Read-only findings. Nothing in Drive or any other repository was changed except the
new files listed in `logs/ACTIVITY-LOG.md`. Private repository names are deliberately not written here (this repository is public).

## 1. What I missed, and what changed

My earlier Drive review (2026-12-11, about 12:00 UTC) pre-dated a consolidation run. Between 18:50 and 23:00 UTC on 2026-12-11
about 38 Location folders were rebuilt with a `00_LOCATION_MASTER_BLUEPRINT.md` (v1.1.0), numbered section folders `01` to `11`,
a Living Documentation and Governance Standard, a 60-policy inheritance matrix, seat charters, SVG blueprints and a six-task gate
tracker (Task 6, Founder sign-off, is still open on the ones read). I then wrote a parallel standard (LDS-01..14) and 44 draft
profiles from the old skeleton. **The Drive blueprint is now the richer, owner-produced standard.** My profiles must be
reconciled to it, not the other way round.

Evidence read this session: the ArcStream and ChronosSphere blueprints in full; titles, sizes and creation times of the other
blueprints (38 found). Not read: the other 36 blueprint bodies, the numbered section folders, the Governance Standard body.

## 2. ArcStream versus ChronosSphere (answered by the blueprints)

| | ArcStream | ChronosSphere |
|---|---|---|
| PID | PID-ARS | PID-CHR (LOC-037) |
| Owns | Task and action scheduling control plane: cron, event dispatch, maintenance windows, scheduled Chaos Party Harmony runs | Time management, activity timelines, point-in-time snapshots and reversion (coordinates Artifactory seal restores) |
| Does not own | Timelines, snapshots, reverting back | Task and action scheduling |
| Lead AI | Chronos | Chronos |
| Agents / Bots | The Timekeeper / Tick-Bot, Tock-Bot | The Timekeeper, The Time-Weaver / Tick-Bot, Tock-Bot, Pendulum-Bot, Sandglass-Bot |
| Code | `workers/cron-service/` (split pending) | `workers/cron-service/`, port 8021 |

Residual overlap to resolve: the same code path is claimed by both; Timekeeper, Tick-Bot and Tock-Bot appear in both rosters;
ChronosSphere's seat and bot descriptions still read as scheduling; PID-ARC is used for ArcStream in one blueprint and for Arcadia in another.

## 3. Topology map versus the Master Framework

The uploaded Trancendos Topology Map defines its own "44 Locations" in **eight Pillars** (Aether, Archive, Sovereign, Forge, Vigil,
Vitalis, Exchange, Wonder) with named Primes, plus an Infinity core bundle (Infinity, Portal, Gate, One, Shards, Admin OS, Pillars, HIVE,
Void; Lighthouse and Nexus marked undecided). The Master Framework copy has 44 Locations in seven pillars.

- Matching by name: about 19 Locations are in both. The map has 25 names the Master does not (for example The Anvil, The Loom, The Kiln,
  The Registry, The Mint, The Map Room, The Infirmary, Dimensional's, Infinity Relay) and the Master has 25 the map does not show by
  name (six of them are drawn as special structures: Infinity, Luminous, Arcadia, The Studio, The Citadel, The Ice Box).
- Pillars and Lead names differ for shared Locations (for example The Cryptex: Security / Renik in the Master, Vigil / The Keeper in the map).
- The map itself says ArcStream was "split from ChronosSphere in Freeze v1".
- **Open owner question:** which set is canonical, or is the map a newer vision that supersedes the Master? Until answered, no profile pillar is changed.

## 4. Repository estate (what is visible to this session)

The session can list about 200 repositories under the `Trancendos` account and reports more exist. Roughly half are forks of other
people's projects (linters, CI actions, security tools, Rust and .NET libraries, Flutter and Avalonia, Devolutions tools). About
twenty-five public original repos were scanned in an earlier pass (`REPO-SCAN-001.md`). GitHub starred repositories cannot be listed
from this session. Forks and starred repos are third-party code: they are reference or candidate dependencies, not Locations.

First new batch (three private repos, shallow clones, measured with `tools/repo_forensics.py`):

| Repo (private) | Code lines (all) | Real source | Tests | Notes |
|---|---:|---|---:|---|
| A: app-builder workspace | 89,294 | about 9,100 in `src`, 4,700 in `scripts`, 2,156 Python (all under `.grok`) | 15 | 72,884 code lines are committed `.vercel` build output; no Dockerfile or README |
| B: derived copy of A | 52,331 | about 7,400 in `src` | 12 | 163 files identical to A (same `app-builder-workspace` scaffold); 37,622 code lines of `.vercel` output |
| C: chat template | 9,655 | TypeScript app under `apps` | 0 | README says it is an "eve Chat Template" (Next.js, Vercel, Neon, Upstash): a vendor template, not original work; no licence file; 179 mentions of Vercel |

Correction (review finding on PR #3): per-directory figures now count code languages only; the first draft also counted Markdown, JSON, YAML and TOML.

Licence note (review finding on PR #3): A and B have no root licence file. The only licences found are nested copies under `.grok/skills`, which belong to those bundled skills, so neither A nor B should be treated as licensed for reuse until the owner confirms. C has none either. The tool now reports root and nested licences separately, skips symlinks and `vendor`, counts only workflow files as CI, and flags oversized files and incomplete totals.

Method limits: shallow clones, no history; line counts are not quality; paid-service counts are text mentions, not proof of use.
Findings that matter: (1) A and B are one codebase twice, so one should be the base and the other a branch or merged; (2) committed build
output inflates size and ties them to a paid host; (3) C is a template, so it is a candidate for the UX/UI template work rather than a Location.

## 5. Drive stragglers

Trancendos/Incoming holds 82 items; about 70 do not look Trancendos-related (dotfolders, app data, installers, personal and work
folders). A sorted move plan is in the private review folder (`Incoming_Straggler_Plan_20261212.md`). The Drive connector cannot move
items it did not create, so the plan is a checklist for the owner. Five items may hold keys or personal or health data and need a human first.

## 6. Next steps (proposed)

1. Owner: confirm canonical 44 (Master or map) and the stragglers.
2. Reconcile LDS-01..14 to the Drive blueprint sections; regenerate profiles from blueprints (ArcStream first).
3. Continue the estate scan in batches: remaining private repos, then forks classified by upstream purpose.
4. Template assessment: compare vendor templates (such as C) with our UX/UI and design standards; merge or reinvent per Location.
