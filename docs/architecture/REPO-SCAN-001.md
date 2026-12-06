# Repository scan (ARCH-SCAN-001, v0.1.0, 2026-12-06, DRAFT for owner review)

Read-only. Nothing was changed in any scanned repository, nothing was pushed to one, and nothing was deleted.
Every number below comes from a script run in this session (`tools/location_evidence.py`, `tools/placement_map.py`,
and a scratch scanner that is not kept), except where a line says "not measured".

## 1. What was and was not scanned

| Group | Count | Status |
|---|---|---|
| Public, non-fork `Trancendos/*` platform repos | 25 | cloned shallow (depth 1) and scanned |
| Public archived AI / Location repos (`the-*`, `*-ai`) | 27 | scanned |
| Private Location repos (names withheld from this public repository) | 6 | attached read-only, scanned. Attaching gives the session credentials for those repos; nothing was pushed. |
| **Total scanned** | **58** | 43 contain source code, 6 are completely empty, 9 hold documentation or a README only (no source code) |
| Forks (dev tools, linters, security-tool forks in `Trancendos` and `Infinity-Trancendos`) | roughly 100 on the first page of the list | **not scanned**: they are other people's code and are not Locations |
| Other private and archived-private repos (names withheld from this public repository; they look like the older Prime/persona, studio and service repos) | roughly 40 | **not scanned yet**. They look like the older persona/Prime repos and are the most valuable next batch. |

The repository list the session can see is capped at 200 entries and reported more exist, so the group sizes for forks and
others are rough counts from the first page, not a full inventory.

**Method limits.** Shallow clones, so no history. The paid-service and CI counts are regular-expression *mentions* in text
files, not proof a service is used or that a workflow runs. Test files are counted by name and by content mention; no test in
any scanned repo was run. A repo being empty or small says nothing about whether the work exists elsewhere (Drive, a fork).

## 2. Where the code actually is

| Repo | Code lines | Tests (files) | Notes |
|---|---|---|---|
| `tranc3` | 567,388 | 353 | The platform. 28 GitHub Actions workflow files **and** 34 files under `.forgejo` (workflows and scripts). |
| `infinity-adminOS` | 222,562 | 134 | "Infinity OS": shell, Infinity-One, Lighthouse, HIVE, Void. Built on Cloudflare Workers and Supabase. |
| `the-observatory` (archived) | 52,373 (top level) | 4 | **Not an observatory**: a flat dump of 132 source files for many Locations (section 5). |
| `cranbania`, `managementcenter`, `infinitystyles`, `magna-carta` | 11,679 / 11,210 / 9,189 / 8,214 | 21 / 13 / 0 / 8 | Applications and a design system. |
| the 27 archived AI/Location repos | 58 to 2,921 each | 1 to 3 each | Small persona/service scaffolds; 9 are 58-line stubs. (`the-observatory`, counted above, is the exception.) |
| 6 empty: `infinity`, `infinity-gate`, `infinity-portal`, `infinity-bridge`, `infinity-shard`, `nubase` | 0 | 0 | No commits at all. |
| 7 README-only: `infinity-one`, `ais-lie`, `entiser`, `thequantummechanic`, `trancendosuniverse`, and the private repos for The Lab and The Artifactory | 0 | 0 | The Lab and The Artifactory repos are placeholders while Tranc3 holds their code. |

Two repos hold 790k of the 921k code lines found. The "one repo per Location" structure the owner describes does not exist yet:
for most Locations the code lives inside Tranc3.

## 3. The catalogue checked against real code

`tools/location_evidence.py` read each of the 43 catalogue code paths in Tranc3 @ `5cb80a5`
(full table: `LOCATION-EVIDENCE.md`, data: `LOCATION-EVIDENCE.json`).

- **All 43 paths exist.** The catalogue's code paths are correct.
- **15 Locations have a production compose service** (`docker-compose.production.yml`, built from the path). A defined service is
  not evidence it is running.
- **18 appear only in development, planned or optional compose files** (Arcadia, Warp Radio, Imaginarium, Sashas Photo Studio,
  TateKing, The Studio, DevOcity, Section 7, The Chaos Party, The Lab, The Workshop, The Academy, The Basement, The Warp Tunnel,
  I-Mind, Resonate, Tranquility, tAimra). Tranc3's own file calls its planned entities "0% to live".
- **10 are in no compose file at all**: The Town Hall, API Marketplace, The Artifactory, Fabulousa, The Citadel, Think Tank,
  Turing's Hub, The Spark, **Cryptex**, The Ice Box. Town Hall, API Marketplace, Think Tank, Turing's Hub and The Spark are `src/` modules that
  run inside the backend process, so absence from compose is expected for them; for Cryptex (security), The Artifactory, Fabulousa and The Ice Box it means none of the compose files I read defines them, so they would not start from those files.
- **The catalogue under-states 8 Locations**: it does not call them deployed but each has a production service: Luminous,
  TranceFlow, ChronosSphere, The Digital Grid, DocUtari, The Library, The Void, VRAR3D.
- **Test files**: 38 of 43 have at least one test file that names the path or module. **No attributable test file** for The
  Artifactory, Fabulousa and The Warp Tunnel; Arcadia, The Citadel and The Workshop sit in shared directories (`web`, `deploy`)
  where tests cannot be attributed by name.
- **Stubs** (fewer than 300 lines): The Citadel (70, configuration), The Workshop (0 code; Forgejo configuration) and The Ice Box (247).

Effect on the completion workbook: `LOCATION-COMPLETION-v2.xlsx` (the original is untouched) applies these measurements to the
three stages they can evidence. Average 27.3% to 33.3%, range 18.8% to 56.2%. It is still a lower bound: Docs, Zero-cost and
Harmonised are unassessed for 42 Locations, and no Location's tests were run.

## 4. Owner-rule conflicts found (regex mentions, not verified usage)

| Rule | Evidence |
|---|---|
| Avoid GitHub Actions / workflows | `tranc3`: 28 workflow files under `.github/workflows` (including `deploy-cloudflare.yml`, `deploy-fly.yml`) alongside 34 files under `.forgejo`; `infinitystyles`: 2; `magna-carta`: 1. The archived `the-observatory` last commit reads "migrate github actions to forgejo and disable gh billing", so the move to Forgejo has started. |
| Avoid Cloudflare Workers | `tranc3` has a `cloudflare/` directory and 110 files that mention Workers (its README says Python workers replace them); `infinity-adminOS` builds on Workers (145 files mention them) and Supabase (53). Its README claims "$0/month"; that claim was **not verified**. The zero-cost inventory records Cloudflare as a paid exception for the domain only. |
| Zero-cost / free dependencies | Mentions of paid or metered services: Stripe (39 files in `tranc3`, 19 in adminOS), Supabase (42 / 53), OpenAI (3 / 16), Anthropic API (1 / 13), Azure (36 / 10). Mentions only; none of these services was contacted. |
| Secrets | No file named like a secret (`.env`, `id_rsa`, `credentials.json`, `*.pem`, `*.key`) exists in any scanned repo. This checks file names only; file contents were not searched for keys. |

## 5. `the-observatory` is a mixed dump, and what to do with it

132 source files (52,373 lines) at the repository root, none of which is mainly about observing. Matching file names against
`config/placement-rules.json` proposes homes for 125 of them (full table: `PLACEMENT-MAP-the-observatory.md`):

| Proposed home | files | | Proposed home | files |
|---|---|---|---|---|
| The Lab (The Dr: code health) | 14 | | The HIVE | 8 |
| The Library (knowledge) | 14 | | Arcadian Exchange (Porter family trading) | 7 |
| The Observatory (monitoring, analytics) | 14 | | Arcadia (email, notifications) | 4 |
| Luminous (orchestration) | 12 | | The Artifactory (versioning) | 4 |
| Royal Bank of Arcadia (finance, Stripe) | 12 | | Cryptex (Guardian) | 4 |
| The Town Hall (gates, governance) | 11 | | Infinity (OAuth, permissions) | 4 |
| DevOcity (pipelines, git) | 10 | | Turing's Hub 3, The Nexus 2, The Lighthouse 1, The Workshop 1 | 7 |
| **Unmapped** (not guessed): `collaboration`, `dataProcessor`, `enhancementsBatch`, `flc`, `professorAthena`, `sampleDataService`, `vitest.config` | 7 | | | |

This is a name-based first pass for review, not a statement of what the code does. It is the clearest example in the estate of
the cross-functioning the owner wants removed, and it also breaks the nanoservice rule (one repo, many Locations). No code was moved.
The repository is archived, so moving anything out needs the owner to unarchive it or to copy files into the Location repos.

## 6. Reusable functions brought into the correct Location (this pass)

| What | Where it landed | Why there |
|---|---|---|
| MCP payload and tool-definition guard (`FN-FLEET-GUARD-001`) and its composition with `authorize()` (`FN-FLEET-GUARD-002`) | The Spark, `spark/fleet/` | The Spark is the MCP platform and its fleet gates tool calls; it had no check on what a tool call contains or on what an external server's tools say about themselves. |
| Layered guard for Tranc3's `/mcp/rpc` | `patches/tranc3/0002-mcp-rpc-layered-payload-guard.patch` (**not applied**: no push access to Tranc3) | The endpoint lives in Tranc3. Additive: the original scanner is unchanged. |
| Location evidence tool | `tools/location_evidence.py` | Rerunnable measurement behind section 3. |
| Placement mapper and rules | `tools/placement_map.py`, `config/placement-rules.json` | Rerunnable first pass for section 5 and for the next dumps. |

**What measuring Tranc3's existing scanner found.** `src/mcp/payload_scanner.py` was wired into `/mcp/rpc` (its own tests pass),
but a probe showed it passes as clean: an injection placed after 20,000 characters of padding, one split by a zero-width space,
one written with fullwidth letters, one with a Cyrillic look-alike letter, and one placed in a JSON key. It also blocked
outright a harmless sentence containing "jailbreak" and a code snippet containing `eval(`. In addition, `handle_rpc()` in
`src/mcp/server.py` dispatches tool calls with **no scan at all**; its only caller is `archive/api_enhanced.py`, so it is not reachable from a
live route in this checkout, but it would bypass the defence if re-mounted. The Spark guard and the patch address each of these;
the guard's tests were mutation-checked (22 of 22 deliberate breakages are caught). With the patch applied in a scratch copy,
Tranc3's existing 8 RPC-level and 49 scanner tests still pass (the same run of 124 also covers the vendored guard's 60 tests and 7 new RPC-level tests), but the full Tranc3 suite was **not** run.

The guard is a pattern heuristic with a small hand-written pattern set. It has not been measured against a labelled corpus,
so its detection and false-positive rates are unknown. Nothing in The Spark calls `authorize()` yet (there is no gateway), so the
guard is a ready component, not a live control.

## 7. Decisions and next steps

| # | Item | Owner decision or next step |
|---|---|---|
| 1 | Apply the Tranc3 patch (and its fail-open choice: scanner errors allow the request, matching the original's policy) | Owner needs to grant push access or apply it. Choose fail-open or fail-closed for `/mcp/rpc`. |
| 2 | `the-observatory` dump: accept, change or reject the proposed homes; unarchive or copy | Owner review of `PLACEMENT-MAP-the-observatory.md`. |
| 3 | Locations with code but no service in any compose file I read (Cryptex, The Artifactory, Fabulousa, The Ice Box) | Owner: are they meant to run, and where is that defined? |
| 4 | Tranc3's 28 GitHub Actions files and the Cloudflare/Fly deploy files | Owner: confirm the Forgejo move and when the GitHub files are archived (copied to an archive folder, not deleted). |
| 5 | Scan the remaining ~35 private and archived-private repos (the Prime/persona repos first) | Attaching each repo is required; say go. |
| 6 | Run the tests the evidence tool only found | A passing run is what earns the "tests" stage in full. |
| 7 | Measure Docs, Zero-cost and Harmonised per Location | Next evidence tool. |
| 8 | Compare `tranc3/PLATFORM_ENTITIES.md` (names, Lead AIs, collision list) with the catalogue in detail | Not done: only PIDs and code paths were cross-checked. |
