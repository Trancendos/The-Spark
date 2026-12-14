# FEDERATED-LEARNING-001: how lessons are absorbed and shared across Locations

Status: proposal, version 0.1, 2026-12-14. Nothing here is built beyond what is marked "exists". Reversible; it changes no Location code.
Owner request (2026-12-14): "what can you learn and absorb from this information… implement smart, intelligent, logical learning solutions and federated systems across the ecosystem".

## 1. What exists today (verified)

| Piece | Where | State |
|---|---|---|
| Lesson records (id, origin, class, what, guard, status, next) | `config/scan-lessons.json` | exists, 12 lessons (L-001..L-012) |
| Owner decisions, append-only | `docs/architecture/OWNER-DECISIONS.md` | exists, DEC-001..DEC-025 |
| Activity log, append-only, guarded writer | `logs/ACTIVITY-LOG.md`, `tools/log_entry.py` | exists |
| Progress and backlog generators | `tools/location_progress.py`, `tools/location_backlog.py` | exists, tested |
| Lessons-learned review step (DEC-023) | delivery plan step 9 | process only, no tooling |

## 2. What the AI learned from this stretch

1. A Location's own checks (lint, format) must run before pushing to it (L-012).
2. Owner edits made after the AI's last write are the intended state (L-011).
3. Tests must read what they claim to verify; loose status ranges hide regressions.
4. Reviewer bots found one real worker weakness (ISS-ART-001); most of their output is noise. Verify each finding against the code before acting.
5. A failing gate is not always ours: ISS-CI-001 is a dependency conflict that predates the PRs.

## 3. Federated model (design)

Principle: each Location keeps its own lessons and data. Only a small, sanitised lesson record travels. No source code, no secrets, no private names, no personal data.

- **Local store (per Location repo):** `lessons/LESSONS.jsonl`, append-only, same fields as `scan-lessons.json` plus `location_id` and `lesson_id` of the form `L-<LOC>-<n>`.
- **Share step:** a lesson with `shareable: true` and a clean sanitiser pass is copied (not moved) to the Spark index `config/lessons-index.json`. The sanitiser is a deterministic rule set (no model needed), so it works offline.
- **Pull step:** a Location reads the index for lessons whose `class` matches its own checks. It proposes adopting a guard; adoption is a story in that Location's backlog, never an automatic change.
- **Authority (tiers):** Bots collect and sanitise, Agents match and propose, an AI per Location decides adoption, the Prime for the area reviews cross-Location patterns (Guardian for security lessons, The Dr for code, Trancendos for DevOps), Tristuran checks alignment, Cornelius signs, the owner holds Tier 0. A lower tier never overrides a higher one.
- **Modes (per your AI rule):** Offline: local store and rule-based matching only. Local Online: adds sync between your own machines. Web: may add public sources such as CVE feeds into lesson candidates, always marked `origin: external` until a human accepts them.
- **Cost:** plain files and rule-based matching, zero cost. A model can rank candidates later but is optional; any model use must be free and recorded in `config/dependency-tracker.json` with a backup.
- **Audit:** every share, pull and adoption writes an activity-log line; nothing is deleted, superseded lessons move to an `archive/` folder.

## 4. What is NOT claimed

- No model is trained and no weights are shared. This is lesson sharing, which is the honest meaning of "federated" at this stage.
- Matching quality is untested. First build is a keyword and class match, measured on the 12 existing lessons.

## 5. Proposed stories (draft, for the Primes to refine)

| ID | Story | Done when |
|---|---|---|
| ST-FED-001 | `tools/lesson_share.py`: sanitise and copy a lesson to `config/lessons-index.json`. | Tests cover secrets, private names and I/O failure. |
| ST-FED-002 | `tools/lesson_match.py`: match a Location's check classes to index lessons and print candidate stories. | Tests on the 12 existing lessons. |
| ST-FED-003 | Add a "pre-push commands" section to the delivery plan from L-012. | Section present and referenced. |
| ST-FED-004 | Lessons-learned review template (what happened, why, prevention, shareable yes/no). | Template used for L-011 and L-012. |

## 6. Placement note

Code files belong in the repo of the Location that owns them. Spark holds only the MCP platform, the index and these tools. The next filing pass (delivery step 1) uses `docs/architecture/LOCATION-GAP-ANALYSIS-LOW4-001.md` section 4 as its move list.
