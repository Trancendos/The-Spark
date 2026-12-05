# Multi-MCP fleet: architecture, inventory and Phase 1 reality check (DOC-FLEET-001, v0.6.0)

## 1. What was built

`spark/fleet/` (SVC-FLEET-001) — nano-services, each vendorable alone. All are standard-library-only except the default network fetcher in `cve_watch.py` (`default_fetch`, which imports `httpx`; pass your own `fetch` callable to avoid it):

| Function | Module | Purpose |
|---|---|---|
| FN-FLEET-REG-001 | `registry.py` | Fleet registry with states `planned < configured < connected < verified`; `authorize()` gates every tool call by tier (writes need tier ≤ 3, a verified server, an enabled write flag and a human approval). |
| FN-FLEET-LEDGER-001 | `ledger.py` | Zero-cost / licence validator. Blocks servers whose cost is unknown or whose licence is proprietary, source-available (FSL, BUSL) or unchecked; requires ≥ 2 compliant servers per role and primary-grade evidence (a read LICENSE file) before `connected`. |
| FN-FLEET-REMEDIATE-001 | `remediation.py` | Closed loop: error-rate signal → correlated recent flag change → disable. Autonomy levels reuse `governance.yaml`. Safeguards: allow-list, cooldown, hourly cap, newest-suspect-only, post-condition re-read, SHA-256 hash-chained JSONL audit. |
| FN-FLEET-SSRF-001 | `ssrf.py` | Resolve-and-validate every address a URL resolves to; catches `2130706433`, `0x7f.1`, `127.1`, IPv4-mapped IPv6, cloud-metadata ranges. |
| FN-FLEET-CMDB-001 | `cmdb_audit.py` | Read-only integrity audit of the EA workbook CSVs (rules CMDB-001…008). |
| FN-FLEET-CVE-001 | `cve_watch.py` | OSV.dev batch + CISA KEV; offline mode serves cache and marks results stale; a KEV hit is priority `act-now`. |

HTTP: `GET /api/fleet`, `/api/fleet/ledger`, `/api/fleet/servers/{id}/promotion?target=`, `POST /api/fleet/remediation/evaluate` (dry-run only; autonomy limited to observe/propose).

Registry data: `config/mcp-fleet.json` (CFG-FLEET-001). Generated tracker: `docs/fleet/VALIDATION-TRACKER.md`.

## 2. External MCP inventory and cost decision

Status is what the registry records, not a claim of connectivity: nothing in this registry has been connected from this session.

| Role | Live floor / free choices | Blocked (kept, not deleted) | Why blocked |
|---|---|---|---|
| Feature flags | Spark flag file (flagd JSON, configured); flagd (planned) | LaunchDarkly MCP | Paid hosted service, licence evidence none. |
| Error tracking | GlitchTip (MIT; evidence secondary) | Sentry MCP | FSL source-available, cost unknown. |
| Secrets | OpenBao (MPL-2.0) | HashiCorp Vault | BUSL-1.1. |
| Metrics | Prometheus HTTP API, mcp-grafana | — | Apache-2.0. |
| DB / CMDB | Spark CMDB audit, postgres-mcp | — | MIT / internal. |
| Vulnerabilities | Trivy, OSV-Scanner, Spark CVE watch | — | Snyk was proposed and replaced by these; it is not in the registry. |
| Forge | Spark forge adapter (planned) | — | Owner policy excludes GitHub Actions/workflows; Tranc3 uses Forgejo. |

Ledger result at this commit: PASS, 0 errors, 11 warnings (all warnings are the blocked/secondary-evidence items above).
Secondary-evidence entries (GlitchTip, Vault) must have their LICENSE file read before promotion.

## 3. Phase 1 reality check (claims from the proposal vs Tranc3 HEAD `5cb80a5`)

| Proposal item | Finding |
|---|---|
| Move health-aggregator mapping out of the worker | `SERVICE_ID_TO_COMPOSE_NAME` was already relocated upstream. No change. |
| CMDB formula / owner fixes | Already fixed upstream. Audit of the real workbook: **0 errors, 15 warnings** (13+ services owned by the `Unmapped` placeholder). |
| Make the Forgejo network `external: true` | Not applied: Tranc3's compose comments document the current definition as a fix for a prior problem; switching would regress it. |
| Set runner `capacity: 1` | Not applied for the same reason (documented prior fix). |
| SSRF on `POST /services` | **Genuine gap**: literal-hostname check only. Patch: `patches/tranc3/0001-health-aggregator-ssrf-resolve-and-validate.patch` (3 files; `git apply --check` passes against the clone). It covers registration time only, runs the blocking DNS lookup in a worker thread, and now rejects a name that does not resolve at registration time (previously accepted);  poll-time IP pinning is still open. Tranc3's own tests were not run here (dependencies not installed). |

Not verified: Prometheus metric names used by `PrometheusSignalProvider` are assumptions about Tranc3's exporters.

## 4. Roadmap

| ID | Item | State |
|---|---|---|
| TASK-FLEET-001 | Fleet registry, ledger, authorisation | done |
| TASK-FLEET-002 | Closed-loop remediation (dry-run API only) | done; live execution needs a real flag provider and owner approval of the allow-list |
| TASK-FLEET-003 | CMDB audit + CVE watch | done |
| TASK-FLEET-004 | Apply SSRF patch in Tranc3 | open — needs push access to Tranc3 |
| TASK-FLEET-005 | Poll-time IP pinning in health-aggregator | open |
| TASK-FLEET-006 | Assign real owners for `Unmapped` services | open — owner decision |
| TASK-FLEET-007 | Read GlitchTip and Vault LICENSE files (upgrade evidence to primary) | open |
| TASK-FLEET-008 | Connect first MCP server and promote to `connected` | open |

Decision for the owner: the default auto-disable allow-list is **empty** and the default thresholds are error rate ≥ 5 %, ≥ 3× baseline, ≥ 50 samples, 15-minute correlation window, 30-minute cooldown, 3 actions/hour. Which flags may ever be disabled automatically is your call.

## 5. Known open items from automated PR review (not fixed in PR #1)

Open items from automated PR review. They mix v0.5.0 baseline findings and findings in code this PR adds (for example the unauthenticated fleet routes); each needs an owner decision or a schema change:

| Item | Where | Note |
|---|---|---|
| **No authentication on any API route** | `spark/main.py`, all routers | Highest priority before exposing the service beyond localhost. Needs a decision on the auth mechanism (API key / mTLS / Infinity-One identity). |
| Repository identity is `full_name` only | `spark/models/entities.py`, `spark/api/routes.py` sync | Same `org/repo` on two forges collides. Needs a `(provider, full_name)` unique key and a migration. |
| Provider attachments dropped in `portable_envelope` | translators | Behavioural design choice per provider. |
| Privacy-sensitive requests can still select a gateway | `model_router.py` | Policy decision (hard-exclude vs warn). |
| Zero-cost gateway can front a paid model | `turings_hub.py` | Policy decision. |
| Workspace refresh/worktree reuse can discard work | `workspace.py` | Needs per-workspace locking and safe worktree re-use. |
| Jobs have no completion/lease transition | `scheduler.py`, jobs routes | API addition. |
| Remediation flag change is logged after the change | `remediation.py` | Needs an intent/outcome (write-ahead) record and restart reconciliation. |
| `AI-BOM` snapshot hash includes a timestamp | `aibom.py` | Hash stable content only. |
| Java policy lookup, Maven double test run, `IMPFY_GGUF_PATH` not read from settings, version-string drift | misc | Small; batch with the next maintenance PR. |

Fixed in PR #1 after review: SARIF fingerprints (line, snippet and scanner fingerprints; a moved finding is followed, not duplicated), database uniqueness for findings and SBOMs with versioned migrations that archive rather than delete duplicates, Gradle without a wrapper, a changed clone URL no longer fetching the old remote, the remediation lock registry growing per temporary path, the Turing's Hub identity file now being loaded (`spark/services/hub_config.py`), SQLite directory creation, atomic job claim, execution limited to the workspace root, shell-less validation, ecosystem misclassification (npm vs yarn/pnpm, plain `pyproject.toml` vs Poetry), single version source, remediation (causal ordering vs the observation time, strict newest-suspect-only, unreadable-flag recording, locked audit/flag writes, torn-write recovery), CVE stale marking on failed enrichment and atomic cache writes, NAT64/6to4 handling in the SSRF guard, `stays_in_tranc3` validation, full OpenAPI parity test.
