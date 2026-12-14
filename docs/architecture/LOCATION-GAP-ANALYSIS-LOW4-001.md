# LOCATION-GAP-ANALYSIS-LOW4-001 - step 4 for the four lowest-scoring Locations, plus the repo move list

Written 2026-12-14. Source: Tranc3 shallow clone at 996c8a2 (read only). Static reading plus one test run. Nothing was changed in Tranc3.

## 1. The four Locations

| Location | Path in Tranc3 | What exists | What is missing | First verified result |
|---|---|---|---|---|
| The Artifactory | `workers/artifactory-service` | One FastAPI worker, 7 routes (health, status, list and create repositories, tags, search, pull), Dockerfile, pinned requirements. | No tests. Not in any compose file. Depends on `Dimensionals.service_auth_fastapi` from the shared package. Talks out over HTTP; storage behaviour not yet checked. | None yet. |
| Fabulousa | `workers/fabulousa-service` | One FastAPI worker, 6 routes (health, status, projects, assets, export), Dockerfile. In-memory cache only. | No tests (13 and 11 now proposed in Tranc3 PRs 1541 and 1542). Not in any compose file. **Correction (2026-12-14):** the earlier reading that it needs a `FIGMA_TOKEN` was wrong. Penpot (self-hosted, free) is the primary backend; Figma is an optional fallback only, and the read routes already return a degraded result when neither is reachable. Writes (create project, export) return 503 when Penpot is down. Figma's licence and limits still go through the dependency tracker, but only because the optional fallback exists. | None yet. |
| The Ice Box | `workers/ice-box-service` | One worker, 6 routes (scan, quarantine list, quarantine detail, release, stats, health) on top of `src/security/ice_box` and `src/security/warp_tunnel`. | Not in any compose file. Its security logic lives in `src`, not in the worker, so it cannot be split out without moving that code too. | **`tests/test_ice_box.py`: 38 tests, all passed (this session).** This is a pass of the existing tests only; it does not show the service runs in production. |
| The Warp Tunnel | `workers/warp-tunnel` | Two entry points: `main.py` (4 routes) and `worker.py` (8 routes, SQLite, hash scan, quarantine delete, metrics). Dockerfile, CVE-aware pinned requirements. Defined in a non-production compose file. | Two overlapping entry points: one must be chosen and the other archived, not deleted. No tests found that target it. Overlaps with the Ice Box scan path (`src/security/warp_tunnel` is used by Ice Box). | None yet. |

## 2. What the code needs (proposed, for the epics in step 7)

1. Own tests for each worker, starting with health, status and one real route each (Artifactory, Fabulousa, Warp Tunnel).
2. A free local test run per worker (no GitHub Actions): `python -m pytest` with pinned deps, recorded in the scan ledger.
3. Put each service in the production compose file once its tests pass, so "deployed" moves from 0 to 0.5.
4. Decide the Warp Tunnel entry point and archive the other copy to the Archive folder for review.
5. Settle the shared `Dimensionals` dependency: all four import it, so it must move with them or become a package (the split map already plans Infinity-Core for this).
6. Fabulousa: confirm a free alternative or free-tier terms for the Figma dependency; keep an offline mode that works without the token.
7. Ice Box and Warp Tunnel: agree which Location owns the shared scan code in `src/security`.

## 3. What I need to do this

- The other 43 Locations' repositories checked out and a recorded test run for each, using the same method as the Ice Box run above.
- Owner decision on item 4 and item 7.

## 4. Repo move list (step 2)

Moving the repositories into the Infinity-Trancendos organisation was attempted for one repo (`artifactory`) with GitHub's transfer, and the proxy refused it ("Access to this GitHub API path is not permitted"). I did not try another route. The owner moves them: on each repository, Settings, Danger Zone, Transfer, new owner `Infinity-Trancendos`; or `gh api -X POST repos/Trancendos/NAME/transfer -f new_owner=Infinity-Trancendos`. A transfer keeps history, issues and settings. Transfer does not delete anything.

| Local checkout | From | To |
|---|---|---|
| ai-archive | `Trancendos/ai-archive` | `Infinity-Trancendos/ai-archive` |
| aifactory-builder | `Trancendos/aifactory-builder` | `Infinity-Trancendos/aifactory-builder` |
| api-marketplace | `Trancendos/api-marketplace` | `Infinity-Trancendos/api-marketplace` |
| arcadia | `Trancendos/arcadia` | `Infinity-Trancendos/arcadia` |
| arcadiaaichat | `Trancendos/arcadiaaichat` | `Infinity-Trancendos/arcadiaaichat` |
| artifactory | `Trancendos/artifactory` | `Infinity-Trancendos/artifactory` |
| central-plexus | `Trancendos/central-plexus` | `Infinity-Trancendos/central-plexus` |
| cornelius-ai | `Trancendos/cornelius-ai` | `Infinity-Trancendos/cornelius-ai` |
| documan | `Trancendos/documan` | `Infinity-Trancendos/documan` |
| drewclaw | `Trancendos/drewclaw` | `Infinity-Trancendos/drewclaw` |
| drewtron | `Trancendos/drewtron` | `Infinity-Trancendos/drewtron` |
| echo-ai | `Trancendos/echo-ai` | `Infinity-Trancendos/echo-ai` |
| guardian-ai | `Trancendos/guardian-ai` | `Infinity-Trancendos/guardian-ai` |
| infinity-worker | `Trancendos/infinity-worker` | `Infinity-Trancendos/infinity-worker` |
| infrastructure | `Trancendos/infrastructure` | `Infinity-Trancendos/infrastructure` |
| iris-ai | `Trancendos/iris-ai` | `Infinity-Trancendos/iris-ai` |
| luminous-mastermind-ai | `Trancendos/luminous-mastermind-ai` | `Infinity-Trancendos/luminous-mastermind-ai` |
| netblocks | `Trancendos/netblocks` | `Infinity-Trancendos/netblocks` |
| norman-ai | `Trancendos/norman-ai` | `Infinity-Trancendos/norman-ai` |
| secrets-portal | `Trancendos/secrets-portal` | `Infinity-Trancendos/secrets-portal` |
| shared-core | `Trancendos/shared-core` | `Infinity-Trancendos/shared-core` |
| the-cryptex | `Trancendos/the-cryptex` | `Infinity-Trancendos/the-cryptex` |
| the-digitalgrid-studio | `Trancendos/the-digitalgrid-studio` | `Infinity-Trancendos/the-digitalgrid-studio` |
| the-lab | `Trancendos/the-lab` | `Infinity-Trancendos/the-lab` |
| the-library | `Trancendos/the-library` | `Infinity-Trancendos/the-library` |
| townhall | `Trancendos/townhall` | `Infinity-Trancendos/townhall` |
| tranc3 | `Trancendos/tranc3` | `Infinity-Trancendos/tranc3` |
| trancendos-ecosystem | `Trancendos/trancendos-ecosystem` | `Infinity-Trancendos/trancendos-ecosystem` |
| trancendos-profile | `Trancendos/trancendos-profile` | `Infinity-Trancendos/trancendos-profile` |
| tranclaw | `Trancendos/tranclaw` | `Infinity-Trancendos/tranclaw` |

`Trancendos/Tranc3` is the source monorepo and is listed in the split map as the place the Location code is split out of; its move is a separate decision.

## 5. Calls made by the AI on 2026-12-14 (proposals, reversible by the owner)

The owner asked not to be questioned on points like these, so each is decided here and can be overturned.

| Question | Call | Why |
|---|---|---|
| Which Warp Tunnel entry point stays | `worker.py` (8 routes, SQLite store, hash scan, metrics, service auth). `main.py` (4 routes, no store) is archived for review, not deleted. | It is a superset of `main.py` and the one that uses the shared auth and the store. |
| Who owns the shared scan code | Each keeps its own: Ice Box owns `src/security/ice_box`, Warp Tunnel owns `src/security/warp_tunnel`. Ice Box calls Warp Tunnel only through its public scan function. | Matches the current import direction and keeps the two Locations separate, with no cross-functioning. |
| Run the test method across the other Locations | Done: `LOCATION-TEST-RESULTS-20261214.md`. 88 of 98 referenced test files pass in the sandbox. | Existing tests, run with a time limit, free packages only. |
| Drive duplicates | Left in place. Trashing my duplicate `Fabulousa` or `Sashas Photo Studio` would also trash the real folders now inside them. Cleanup waits until those are moved out. | Safe default; no deletion. |
