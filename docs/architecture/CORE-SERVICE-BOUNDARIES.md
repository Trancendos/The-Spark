# Core-service boundaries (ARCH-BOUND-001, v0.1.0)

**Goal (owner, 2026-12):** platforms collaborate through core services without cross-functioning
services, coupling, lag or degradation. This document records what is enforced today and what is not.

## What is enforced (and tested)

| Mechanism | File | What it guarantees |
|---|---|---|
| Domain map | `config/boundaries.json` | Every `spark/**/*.py` belongs to exactly one domain (longest-prefix match). |
| Boundary checker | `spark/governance/boundaries.py` | AST-based; a module may import only its own domain or domains named in `may_import`. Only `spark.main` and `spark.api.routes` (the composition root) may wire domains together. A module in no domain fails the build (BOUND-002). |
| Tests | `tests/test_governance.py` | The repo has 0 violations; the checker demonstrably catches cross-domain, relative, and `from pkg import submodule` imports. |
| Router split | `spark/api/{avatar,hub}.py` | Avatar and Turing's Hub HTTP surfaces are separate routers. A test asserts all 36 operations are identical to the archived v0.5.0 `routes.py`. |

Run locally: `python -m spark.governance.boundaries` (exit 1 on violation). No CI service is used; this runs
in the test suite and can be called from a local git hook.

## Domains

`core` (config, db, models) ← `scanners` ← `analysis` (scanning, risk, ingestion, patterns, scheduler …);
`ai` (Impfy); `hub` (Turing's Hub, model router, providers, portable envelope); `embodiment` (avatar pipeline,
embodied AI); `fleet`, `governance` (stdlib-only, import nothing from Spark); `api*`; `web`.

## Honest assessment of the starting point

- Module-level coupling inside Spark was already low: no service imported another outside its own
  group (the "4 cross-service imports" were all inside one domain: `model_router→turings_hub`,
  `foresight/logic_cores→probability`, `validation→ecosystems`).
- The real problems were **placement** and the **composition root**: avatar/embodied/Turing's Hub code lives in a repo whose
  charter is defect repair, and `routes.py` mounted everything in one 519-line module. The router split addresses the second;
  `config/split-map.json` records the first.
- The boundary checker enforces *import* isolation only. It does **not** verify runtime coupling (shared database tables:
  `spark.models.entities` holds avatar and embodied tables used by the `api_avatar` domain, which is a known leak
  recorded here rather than hidden) and it says nothing about Tranc3's 92 workers.

## What is not done

- Avatar and Hub code has **not** been moved out of this repository: the target repositories either do not exist
  (Turing's Hub) or are not attached to this session (luminous-mastermind-ai). The split map says where it goes and the
  boundary rules mean it can move without edits elsewhere.
- Contracts between services (typed request/response schemas per core service) are not yet written. Proposed next step:
  one JSON-schema file per core service under `contracts/`, checked by the same governance package.
- Runtime resilience (timeouts, circuit breakers, back-pressure between platforms) is outside this change.
