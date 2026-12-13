# REPO-SPLIT-002: what the code in nine private repositories can feed, by Location

Status: DRAFT for owner review. Date: 2026-12-12. Tool: TOOL-EXTRACT-001 (`tools/repo_extract.py`).
Privacy: this repository is public. The nine repositories are private, so they appear here only as
letters A to I. The letter-to-repository key is held by the owner and is not in this repo.

## What was done

1. Each repository was shallow-cloned read-only. Nothing was pushed to any of them.
2. Each file was assigned to a Location by path prefix, using a per-repository map (kept out of
   this repo because it names the repositories).
3. Regular files were copied into `staging/<PID>/<letter>/<path>` with a `MANIFEST-<letter>.json`
   (path, Location, bytes, sha256). Symlinks, `.git`, `node_modules`, `.vercel`, `vendor`, files
   over 1,000,000 bytes and secret-like names were skipped. The name filter checks `.env*`, `.pem`, `.key`, `.p12`, `.pfx`,
   `id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`, `credentials` and `secret*.json`, and the `.ssh` and
   `.gnupg` folders. It looks at names only, so it is not a guarantee that no key or token is inside a
   staged file: the staged content must be reviewed before any upload.
4. Nothing from the staging area has been committed here or uploaded to Drive.

## Result

699 files staged. 403 were assigned to a Location; 296 landed in `UNASSIGNED`.

| Location | Files | From |
|---|---:|---|
| ART The Artifactory | 109 | A 10, B 16, C 83 |
| DEV DevOcity | 82 | A 43, B 39 |
| INF Infinity | 43 | A 19, B 19, C 5 |
| LIB The Library | 34 | A 19, B 8, C 2, E 1, G 4 |
| NXS The Nexus | 25 | A 13, B 9, D 1, H 1, I 1 |
| CRX Cryptex | 23 | F 23 |
| OBS The Observatory | 22 | B 21, D 1 |
| LUM Luminous | 14 | C 14 |
| DOC DocUtari | 13 | E 13 |
| TWH The Town Hall | 11 | G 11 |
| WRK The Workshop | 7 | A 7 |
| VR3 VRAR3D | 7 | A 7 |
| THB Turing's Hub | 4 | A 4 |
| STD The Studio | 4 | A 2, B 2 |
| APM API Marketplace | 4 | D 4 |
| HVE The HIVE | 1 | D 1 |
| UNASSIGNED | 296 | mostly config, lockfiles and READMEs |

Read this table with care. The mapping is by folder name, not by reading every file. ART holds 83
files from one chat template (C) only because its UI components sit under `components/`. The
`UNASSIGNED` group is mostly `package.json`, lockfiles, lint and build config, Dockerfiles and
READMEs, which belong with whichever Location adopts the code.

## Parts worth reusing

These are the pieces I would carry into a Location first. Each still needs a read-through by the
Location's owner before use.

- **Provider router (A, B) to THB.** A deterministic, fail-closed router that picks an AI provider
  through hard gates: licence, cost, hardware, revenue cap and UK availability. Priority is fixed,
  not learned. It is the closest thing in the estate to the zero-cost rule written as code.
- **Provider catalogue (A, B) to THB.** Includes an "own code, no model" option, which fits the
  Offline mode requirement.
- **Persona and avatar code (A, B) to VR3 and LUM.** Parametric avatars and governance personas.
- **Auth library (A, B, C) to INF.** About 19 files in A and B. Check against the Infinity design
  before adopting; C's auth is bound to a hosted stack.
- **Connector readiness and peer-to-peer code (A, B) to NXS.**
- **Circuit breaker and event bus (D) to NXS and HVE.** These are shared functions, so they fit the
  "Dimensional" idea better than a Location of their own.
- **Compliance scanner and auto-remediation (G) to TWH.** Its free-tier variant matches the
  zero-cost rule. Its GitHub Actions fixer conflicts with the no-Actions rule and should not be
  carried over as it stands.
- **Secrets portal (F) to CRX.** Manages GitHub Secrets, so it is tied to GitHub; judge it against
  Cryptex's scope before moving it.
- **Graph components (B) to OBS.** A network-graph view, relevant to the relationship graph the
  owner has not yet started.
- **Check scripts (A, B) to LAB.** Brand check, auth-invariant check, browser smoke test.

## Problems found

- **No root licence in A, B or C.** A and B carry only licences inside bundled skills. Until the
  owner adds one, reuse rights are unclear, even inside the estate.
- **A and B overlap.** 163 files are identical. One should become the source and the other a
  deliberate fork, or they should be merged.
- **Committed build output.** A holds roughly 72,900 lines of committed `.vercel` output, which
  inflates any size or line-count figure. It was excluded from staging.
- **Cost couplings that conflict with the £0 rule.** A and B are coupled to Vercel. C is coupled to
  Vercel, Neon and Upstash. E is coupled to Gemini. Each needs a zero-cost substitute or a
  fail-closed fallback before adoption. I have not checked current free-tier terms; that belongs in
  the dependency validation tracker.
- **The archived `-ai` repositories are stubs.** Two sampled earlier plus H and I are the same
  8-file template with a 26-line class (start, stop, status), one test, and a one-line role. They
  hold no logic. They are useful only as the template shape for a Tier 3 to 5 nanoservice.

## Templates and the hybrid approach (proposal, nothing built)

1. **Nanoservice template.** The 8-file stub is already the right shape. Add a manifest naming the
   tier, the Prime and Orchestrator it reports to, and its Offline, Local Online and Web modes, so
   the hierarchy rule (a Bot cannot outrank an Agent, and so on) can be checked by a script.
2. **UI template.** C's chat components are the nearest existing UI base. Before adopting, check
   them against the owner's standard: ARIA, black and white modes, movable cards and widgets, low
   to no code styling. I have not run that check.
3. **Hybrid migration.** Keep The Spark as the MCP platform. Move code into Locations one segment
   at a time, behind the router's gates, with the old copy archived (not deleted) and each move
   logged under a Task ID.
4. **Adapt and learn.** Today the router does not learn. A small, honest version: log each call's
   outcome (success, latency, cost, gate that fired) to a local file, and have a script propose
   priority changes that the human approves. Chaos Party testing is a natural source of outcomes.
   This is a proposal, not a measured result.

## Decisions needed from the owner

1. Which 44 Locations are canonical: the Master Framework list or the Topology Map list.
2. Add a root licence to A, B and C, and choose the licence.
3. Make A the source and treat B as a fork, or merge them.
4. Approve the staged copy being uploaded to the private Drive review folder (new files only).
5. Whether to attach more of the roughly 20 unscanned private or archived repositories. The sample
   suggests most are stubs.
6. The private repository names already in `main` and in the history of this PR's branch (see
   `logs/ACTIVITY-LOG.md`, `privacy_fix`).

## Verification

`tests/test_repo_extract.py` covers the copy rules (4 tests). Full suite: 577 passed, 1 skipped.
Boundary check: PASS, 0 violations. Counts above come from the generated manifests.
