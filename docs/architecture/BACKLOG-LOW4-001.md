# BACKLOG-LOW4-001 - epics and stories for the four lowest-scoring Locations (step 7 of DEC-023)

Version 0.1.0, 2026-12-14. Status: draft for the approval chain (Tristuran review, Cornelius sign-off, then the gate review board). IDs follow Product (PID), Epic (EP), Story (ST), Issue (ISS), Task (TK). Stories are small enough for one test run to prove them. "Done" means the named test passes in the free local runner, recorded in the scan ledger, not that someone says so.

Zero-cost rules apply: no GitHub Actions or workflows, no Cloudflare Workers, free dependencies only, with a backup alternative recorded for each in the dependency tracker. Nothing is deleted: replaced code is copied to the Archive for review.

## EP-ART-001 The Artifactory (PID-ART) - reach tested and deployed
| Story | Description | Done when | Version |
|---|---|---|---|
| ST-ART-001 (built: Tranc3 PR 1541, 13 tests pass) | Own tests for `/health` and `/artifactory/status`. | Tests pass locally; recorded. | 0.1 |
| ST-ART-002 (built: Tranc3 PR 1541, 13 tests pass) | Tests for repository list, create, tags and search, with storage behaviour written down. | Tests pass; storage design noted in the Location docs. | 0.1 |
| ST-ART-003 (built: Tranc3 PR 1541, 13 tests pass) | Tests for `/artifactory/pull` including failure paths (network down, bad name). | Tests pass without network. | 0.1 |
| ST-ART-004 | Add the service to the production compose file. | Service defined; "deployed" stage moves to 0.5. | 0.1 |
| ST-ART-005 | Decide how the shared `Dimensionals` auth is provided (move with it or package). | Decision recorded; import works from a clean install. | 0.1 |

## EP-FAB-001 Fabulousa (PID-FAB) - works with and without the Figma token
| Story | Description | Done when | Version |
|---|---|---|---|
| ST-FAB-001 (built: Tranc3 PR 1542, 11 tests pass) | Own tests for health, status, projects, assets and export. | Tests pass locally. | 0.1 |
| ST-FAB-002 (already true for reads; pinned by Tranc3 PR 1542) | Offline mode: reads return a degraded result with neither Penpot nor Figma; writes return 503. | Tests prove no exception and the 503 on writes. | 0.1 |
| ST-FAB-003 (lower priority: Figma is optional) | Record Figma's licence, free-tier limits and a backup alternative in the dependency tracker. | Tracker entry validated; cost risk stated. | 0.1 |
| ST-FAB-004 | Persist or document the in-memory cache behaviour. | Behaviour tested and written down. | 0.1 |
| ST-FAB-005 | Add to the production compose file. | Service defined. | 0.1 |

## EP-ICB-001 The Ice Box (PID-ICB) - own its security code and deploy
| Story | Description | Done when | Version |
|---|---|---|---|
| ST-ICB-001 | Keep the 38 passing tests as the baseline; add them to the scan ledger. | Ledger shows 38 passes with date and commit. | 0.2 (baseline of 38 recorded in the log; the scan ledger does not fit test runs) |
| ST-ICB-002 | Define the public scan interface between Ice Box and Warp Tunnel and test it. | Interface tests pass; no other cross-imports. | 0.2 built for the worker routes (Tranc3 PR 1544); the Warp Tunnel interface test is still open |
| ST-ICB-003 | Tests for quarantine release and stats edge cases. | Tests pass. | 0.2 built (Tranc3 PR 1544, 14 route tests; 52 pass with the original 38) |
| ST-ICB-004 | Add to the production compose file. | Service defined. | 0.1 |

## EP-WTP-001 The Warp Tunnel (PID-WTP) - one entry point, tested, deployed
| Story | Description | Done when | Version |
|---|---|---|---|
| ST-WTP-001 | Make `worker.py` the single entry point; copy `main.py` to the Archive for review. | Archive copy exists; service starts from `worker.py`. | 0.1 |
| ST-WTP-002 (built: Tranc3 PR 1543, 18 tests pass) | Tests for scan, hash scan, scan history and quarantine delete. | Tests pass with a temporary SQLite file. | 0.1 |
| ST-WTP-003 (built: Tranc3 PR 1543) | Tests for metrics and stats. | Tests pass. | 0.1 |
| ST-WTP-005 (new, from PR 1543) | Decide whether quarantine "release" should move the file back instead of deleting it: `DELETE /quarantine/{id}` currently deletes the quarantined file, so a released file cannot be recovered. Owner design decision. Also found by a reviewer bot on PR 1543 and not yet confirmed against the code: the quarantine file path comes from the content hash and filename, so scanning the same threat twice gives two rows pointing at one file; releasing one row deletes the file and leaves the other row marked quarantined with no file. Fix options: one file per scan, or keep the file until no quarantined row references it. | Decision recorded; behaviour and test updated to match, including a test for the double-scan case. | 0.1 |
| ST-WTP-004 | Move to the production compose file once tested. | Service defined in production. | 0.1 |

## Issues raised from the first test run
| Issue | Location | Description | Linked story |
|---|---|---|---|
| ISS-TWH-001 | The Town Hall / node registry | `NodeType.SPARK_TOOL` is in the enum but missing from the node registry; `test_compatibility.py` fails. | EP-TWH-001 (to be written) |
| ISS-SEC-001 | Security logging | A failed workflow leaves `ExecutionState.error` as `None`; `test_penetration.py` fails. | EP-SEC-001 (to be written) |
| ISS-ART-001 | Artifactory | `_validate_gitea_path` uses `startswith`, so a path such as `/api/v1/packages-extra` passes an allow-list entry for `/api/v1/packages`. Found by a reviewer bot; I have not yet confirmed it against the allow-list entries. Fix belongs in the worker, with a segment-boundary check and a test. | Worker change, owner to approve |
| ISS-CI-001 | Tranc3 CI (outside our control) | On PRs 1541-1543: Ruff Lint failed because of my test files (fixed and pushed). "Production merge gate" fails at pip install: `requirements-security.txt` conflicts with `filelock==4.2.1`, which is not touched by these PRs. "Service Topology" also fails. Checked 2026-12-14 against the base commit `996c8a2` of Tranc3 main: Production merge gate and Service Topology both fail there too, and Ruff Lint passes there. So both are on main already and not caused by these PRs. After my fixes Ruff Lint is the only check that was mine. | Open on Tranc3 main; owner or the Tranc3 maintainers to fix |
| ISS-ENV-001 | Test environment | Submodules not checked out in the shallow clone; `test_ci_register.py` cannot run. | Runner setup |

## Approval route (step 8)
1. Draft here (done). 2. Tristuran reviews alignment (Town Hall, governance and compliance). 3. Cornelius MacIntyre signs. 4. Build per story. 5. Gate review board assesses. Feedback becomes requests or incidents, then new stories; a mistake triggers a lessons-learned review.
| ST-WTP-005 (closed by DEC-026) | Closed, not applicable: the Warp Tunnel does not manage quarantine release; the Ice Box sandbox is quashed when the entity is finished, and Cryptex confirmation goes to Neonach. Original text above is kept for the record. | closed | 0.2 |
