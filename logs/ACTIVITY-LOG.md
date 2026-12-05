# Activity log (append-only)

| ID | Date | Action | Result |
|---|---|---|---|
| ACT-0001 | 2026-12-04 | Located Drive "The Spark" folder; listed Drive roots | Done |
| ACT-0002 | 2026-12-04 | Investigated proposal's Phase 1 claims against Tranc3 HEAD 5cb80a5 | Most already fixed upstream; 2 changes would regress documented fixes (not applied); SSRF gap real |
| ACT-0003 | 2026-12-04 | Added `spark/fleet/` (v0.6.0), `/api/fleet`, 107 tests | Committed bfac3e1 |
| ACT-0004 | 2026-12-04 | Split `routes.py` into core + avatar + hub routers; original archived to `archive/api/routes-v0.5.0.py` | 36/36 operations identical (tested) |
| ACT-0005 | 2026-12-04 | Added `config/split-map.json` + validator; checked every Tranc3 path exists in the clone | 0 errors |
| ACT-0006 | 2026-12-04 | Added `config/boundaries.json` + AST boundary checker + tests | 0 violations; 123 tests pass |
| ACT-0007 | 2026-12-04 | Built Tranc3 SSRF patch; `git apply --check` against clone | Passes; NOT applied (read-only access) |
| ACT-0008 | 2026-12-04 | Audited real EA workbook | 0 errors, 15 `Unmapped` owner warnings |
| ACT-0009 | 2026-12-04 | Bounded Drive documentation scan; wrote splice map | Partial by design; see DOC-SPLICE-MAP |

## 2026-12-04 — Duty matrix (draft)
- Added `docs/architecture/DUTY-MATRIX.md` and a `duties` note in `config/split-map.json`, recording the owner's statement: Spark = MCP platform; API marketplace works alongside it; Infinity owns login/auth (Lighthouse probably token genesis); registries and docs belong in other locations that Spark reads.
- Nothing moved or deleted. Targets for fleet/governance modules await owner choice. 157 tests pass.

## 2026-12-05 — Drive placement (owner-approved assessment)
- Owner approved the placement assessment and asked for it to be applied to Google Drive folders (not repo code). Created seven new markdown specs; nothing edited, moved or deleted.
- Cryptex: CVE-WATCH-SPEC.md (1bMM-7QtO0PxPBLsLerelbBO5R88UjpuR). Guardian: SSRF-GUARD-SPEC.md (1T2W5BQ5_CfAl9zi1rFU6J2sK9z08A6j1). Royal Bank of Arcadia / 01 Architecture & Specs: MCP-FLEET-COST-LEDGER-SPEC.md (1u16Xc_n7rfpgYdfEw-cuNlCkw7FC7oOi). Town Hall / Policies & Procedures: MCP-FLEET-PROMOTION-POLICY.md (1xx9hr_VRc0FPmhmpUOK5gYVmIITOWhSH). Town Hall / ITIL: CMDB-AUDIT-RULES.md (1wMi48EV5zF4nJ0uswhFw67OMN-V65Mq3). Observatory / 03 Decisions and Documentation: REMEDIATION-AUDIT-CHAIN-SPEC.md (14xn03PtnwW1C-RTdLBAj95m5-zJtNJKU). The Spark: SPARK-PLACEMENT-NOTE-2026-12.md (16JVG_CIQxUHJI_dHjFkTYDRpgtl8kAN8).
- Open: registry blend vs Spark HUB.md (registry is a listed Spark concern); SSRF not yet diffed against Tranc3 Dimensionals/url_validation.py; CMDB audit and remediation-audit homes are my inference, not owner-named.

## 2026-12-05 — Review follow-ups (owner-requested)
- Ingest: SARIF fingerprints now use scanner fingerprints, snippets or line+column, resolve `artifactLocation.index`, and keep identical in-document results distinct. A line-anchored finding that moved up to 25 lines is followed (`moved` in the response), not duplicated.
- Database: unique indexes on findings (repository, fingerprint) and SBOMs (repository, content hash); `spark/core/migrations.py` adds versioned idempotent migrations run at startup; duplicates found in an existing database are copied to `archived_findings` / `archived_sbom_documents` before removal and references are re-pointed. Lost insert races count as duplicates.
- Gradle uses `./gradlew` (or `sh gradlew`) when present, else `gradle` on PATH. Workspace refresh repoints `origin` when the clone URL changed. Remediation lock registry holds weak references.
- Turing's Hub: `spark/services/hub_config.py` loads and validates `config/turings-hub.yaml` (or the example); `GET /api/turings-hub/identities`. Added `pyyaml` (MIT) as a dependency; JSON is accepted as a fallback format.
- API Marketplace identified by the owner as Drive `Financial/API Marketplace`; recorded in the duty matrix. 201 tests pass.

## 2026-12-05 — Location catalogue
- Owner questioned whether all locations were understood. Read the 43 Drive LOCATION-PROFILE.md files and wrote docs/architecture/LOCATION-CATALOGUE.md (draft, awaiting owner correction). No placement decisions changed; no Drive or repo files moved or deleted.
- Also: wrapped the remaining I/O failure sites (missing git on remote sync, rmtree, flag-file read) in typed errors, 223 tests pass (084f83a).
- Remediation: trace found the audit record was written after the flag change, so an audit-write failure left an unrecorded change that also escaped the cooldown and hourly cap. Added a write-ahead "attempting" record before set_flag; if it cannot be written the flag is left unchanged (decision "failed"). "attempting" is not counted as an execution. Test added; 224 pass.
- Remediation: audit-log read/lock failures now raise AuditLogError (typed, no path or contents); dry-run route returns 503 on it; tests for read/lock failure, post-change append failure and the 503. 
- Remediation: per-site I/O review. AuditLog.append/verify and the lock's flock now raise AuditLogError for any file-system failure (test updated: a failed atomic replace is an AuditLogError). Left raw on purpose: mkdir in constructors (fails at startup, loud, nothing to protect yet) and the flag-file atomic write (any provider failure is already caught in _execute and recorded as a failed decision).
- Remediation/workspace: the remaining raw I/O sites are now typed: mkdir in WorkspaceManager (root and _repairs) -> WorkspaceError; AuditLog constructor mkdir -> AuditLogError; FileFlagProvider.set_flag OSError -> FlagStoreError. Tests added; 230 pass.
- Owner rule (2026-12-05): all testing is managed by The Chaos Party (Mad Hatter, Alice Dream); tests may be held at Locations in a "Chaos Node". Duty matrix testing rows merged into one Chaos Party row (the earlier "deterministic: The Lab" row superseded); catalogue updated. No tests or code moved. Added tests for chmod, cleanup-unlink and unlock failures in remediation; all pass.
- Coverage check of the I/O error paths (coverage.py, dev-only): added tests for git-missing in _git, lock-acquire failure and verify OSError; 233 pass. Remaining uncovered: verify's second read_text failing after the first succeeded, KeyError branches, and clone/worktree bodies covered by other test files.
- Workspace: clone_or_refresh and create_repair_worktree now exercised against a real local git repo (fresh clone, refresh, worktree, duplicate branch and missing branch -> WorkspaceError). workspace.py coverage 94%, remediation.py 98%; 235 pass.
- Workspace: stale non-git directory, worktree path-escape and existing-worktree removal now tested; workspace.py 100% line and branch coverage. 237 pass. Script re-run on the final code: same 11 flagged sites, all inside wrapped helpers.
- Owner decision (2026-12-05): HawkScan (StackHawk) is rejected. It needs a paid StackHawk subscription (checkout seen at GBP 8.01/month), which breaks the zero-cost model. It must not be listed as a pending check. Security scanning of this repo uses only free, locally run tools, each to be recorded in a dependency validation tracker (licence, cost, fallback) before use. No payment was made.
- Coverage check: all nine I/O lines flagged by the script in remediation.py are executed by the tests (coverage data); the file is unchanged since the caller-chain check.
- Added tools/io_chain_check.py (stdlib only): per-site I/O check that follows callers transitively. On 5b203ce: workspace.py 6 sites, remediation.py 24, hub_config.py 1; 0 uncovered. Run: python -I tools/io_chain_check.py spark/services/workspace.py spark/fleet/remediation.py spark/services/hub_config.py
- Dependency validation tracker (owner request 2026-12-05): config/dependency-tracker.json (13 entries: the 8 declared dependencies, coverage, candidate tools bandit / pip-audit / semgrep, and HawkScan as rejected with its cost evidence) and tools/dependency_tracker.py (stdlib only). Enforces: every declared dependency tracked, free cost, allowed licence, weak-copyleft only for security tools run as a separate process, verified within 90 days, fallback present, rejection reason. 16 tests; 253 total pass. Live --refresh against PyPI: no licence drift. Candidates are NOT installed or run yet. Open: Semgrep's published rule sets have their own licence terms, not yet read; fallback licences for starlette and hypercorn not yet verified; the tracker is not yet wired into a routine run.
- tools/io_chain_check.py now recognises urlopen (it had missed the network call in tools/dependency_tracker.py). Tracker refresh now also catches http.client.HTTPException, TypeError and AttributeError; tests cover HTTP error, timeout, truncated response, bad JSON and wrong shape. 258 pass.
- io_chain_check.py: its own file read is now wrapped, and it exits 1 when a site is uncovered or a file cannot be analysed (tested). 259 pass.
