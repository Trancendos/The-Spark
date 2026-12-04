# Duty matrix (ARCH-DUTY-001, v0.1.0, DRAFT)

Purpose: say which platform owns which duty, so The Spark uses other platforms' services instead of
re-implementing them. Status of each row is stated honestly:

- **owner-stated (2026-12-04)**: said by the owner in this session.
- **documented**: found in Tranc3 docs I read (`PLATFORM_ENTITIES.md`, `docs/services/*/README.md`, `ISO27001_SOA.md`, `ACTION-BACKLOG.md`).
- **proposed**: my inference. Needs owner confirmation. No code has been moved on the strength of any proposed row.

| Duty | Owner platform | Basis | The Spark's role |
|---|---|---|---|
| MCP tool registry and tool access for AIs | **The Spark** | owner-stated; documented | owns it |
| API catalogue / API marketplace | **API marketplace** (repo not identified yet) | owner-stated | Spark consumes and lists marketplace APIs as MCP tools, and works closely with it |
| Login, authentication, token verification | **Infinity** (Portal / One / Gate) | owner-stated; documented | calls Infinity to verify a caller's identity and tier; never issues credentials |
| Identity / token genesis | **The Lighthouse** (probably) | owner-stated ("probably"); documented | consumer only |
| Fleet registry, licence/cost ledger, CMDB audit, CVE watch, SSRF guard, flag remediation, governance checkers | **Not Spark** (target to be chosen by owner) | owner-stated that docs and registries belong elsewhere | read access and use, via an interface |
| Documentation and doc registry | **DocUman / The Library / Knowledge domain** (to be chosen) | owner-stated; proposed target | reads |
| Testing, deterministic | **The Lab** | documented | runs nothing of its own beyond its own unit tests |
| Testing, adversarial / mutation | **The Chaos Party** | documented | none |
| Penetration testing, integrity scanning | **Cryptex** (and Warp Tunnel, open question) | documented | none |
| Secrets | **The Void** | documented | none |
| Audit ledger | **The Observatory** | documented | emits events |
| Rollouts, DevOps | **DevOcity / The Workshop / Trancendos** | documented | none |
| Compliance | **The Town Hall** | documented | none |

## What this means for code already in this repository

The fleet and governance modules I added (`spark/fleet/*`, `spark/governance/*`, `spark/api/fleet.py`,
`config/mcp-fleet.json`, `docs/fleet/*`, `docs/architecture/*`) were placed here without checking duty
ownership. By the owner's statement they are the wrong home for the registry, ledger and documentation.

Not done, and why: I have **not** moved or deleted them. Their target repositories are not chosen, several
do not exist yet, and your standing rule is that nothing is removed without an archived copy and review.
Proposed order once targets are chosen: (1) create the target, (2) copy the modules with history,
(3) leave a thin Spark client that reads them over an interface, (4) archive the originals under `archive/`.

The one exception that is already correct: `patches/tranc3/0001-health-aggregator-ssrf-resolve-and-validate.patch`
fixes code in Tranc3 and was never meant to live in Spark long term.

## Open questions for the owner

1. Which repository is the API marketplace?
2. Where should the MCP fleet registry and ledger live: the Library, the Observatory, or a new repo?
3. Where should CVE watch and the SSRF guard live: Cryptex, The Guardian's platform, or Infinity-Core?
4. Does the Spark's MCP tool registry keep a local copy of the fleet registry, or read it at run time?
5. Warp Tunnel versus Cryptex for integrity scanning (unchanged from the earlier question).
