# Documentation splice map (ARCH-DOCS-001, v0.1.0)

**Scope and limits (read first).** Google Drive is large (not counted here); the searches run returned many vendored third-party
bundles (the same `architecture.md` / `template-architecture.md` files repeated across many folders) and Drive's connector marks every
file `canEdit: false`, so documents cannot be moved or edited from here. This map therefore covers the
*estate documentation that was actually read*, not an exhaustive crawl. Anything not listed was not assessed.

## Read and authoritative

| Document (Drive / repo) | Authoritative for | Belongs with | Notes |
|---|---|---|---|
| `REPO-SPLIT-DECISIONS.md` (Tranc3 `docs/governance/`; Drive id 1UuS1-XGRL8pYh6nH-AWskGpB2u2oiMvF) | The five owner decisions and target map | Tranc3 governance → mirrored in `config/split-map.json` | Source of truth for `source: owner-decided` rows. Missing at Tranc3 HEAD of the clone used here; present in Drive. |
| `03-REPO-SPLIT-MAP.md` (Drive 1_d0Ni8xboIVJBXDTwpE3z1LNBW6nFL5q) | Generated per-Location view of the same map | Drive `_Documentation` | Generated from the file above (header says so); do not hand-edit. |
| `tranc3-repo-split.md` (Drive 1CWr1GCn6nNPPZ4tmLrAaMruummfYSymd) | Agent-memory pointer | Memory only | Not documentation. |
| `MONOLITH-EXTRACTION-FINDINGS.md` (Tranc3) | What can move and when (in-process callers) | Tranc3 governance | Constrains every `later` row. |
| `PLATFORM_ENTITIES.md` (Tranc3) | 43 Locations, ID taxonomy (PID/AID/SID/NID) | → Infinity-Core (`src/entities/`) | Spelling "Imfy" is canonical over this repo's "Impfy". |
| EA workbook CSVs (Tranc3 `docs/architecture/ea-workbook/`) | CMDB: services, deployments | Tranc3 (stays) | Audited by `spark.fleet.cmdb_audit`: 0 errors, 15 warnings (placeholder owners). |
| Spark `docs/*.md` (4 files) | Cornelius R&D, enterprise research, fabric blueprint, Turing's Hub | Split by topic below | |

## Splice of this repository's own documents

| File | Target | Reason |
|---|---|---|
| `docs/TURINGS-HUB-MULTI-AI-FABRIC.md` | Turing's Hub repo (when created) | Hub design; the Hub code in `spark/` is already isolated in the `hub` domain. |
| `docs/CORNELIUS-DIGITAL-HUMAN-RD.md` | luminous-mastermind-ai | Decision 2: avatar pipeline belongs to Luminous. |
| `docs/INTELLIGENCE-FABRIC-BLUEPRINT.md`, `docs/ENTERPRISE-RESEARCH-2026-09.md` | Stay (Spark charter) | Cross-cutting; reviewed with the owner before any move. |
| `docs/architecture/*`, `docs/fleet/*` | Stay | Spark governance and fleet. |

## Gaps found (not fixed by this change)

- Drive contains duplicate copies of the same architecture templates across many folders; consolidation needs a
  human decision per folder and write access the connector does not grant.
- The Drive `00-ESTATE-INDEX.md` is described as naming the intended home for each unassigned Location. It was not read in
  this session, so the 33 unassigned Locations have no verified Drive destination here.

## Drive placements written 2026-12-05

Seven new markdown documents were added to Drive Location folders (no existing file touched). Homes marked *inferred* were not named by the owner.

| Document | Drive folder | Basis |
|---|---|---|
| CVE-WATCH-SPEC.md | Cryptex | owner-stated |
| SSRF-GUARD-SPEC.md | The Guardian (AI's) | owner-stated |
| MCP-FLEET-COST-LEDGER-SPEC.md | Royal Bank of Arcadia / 01 Architecture & Specs | owner-stated (cost half) |
| MCP-FLEET-PROMOTION-POLICY.md | Townhall / Policies & Procedures | owner-suggested (registry blend) |
| CMDB-AUDIT-RULES.md | Townhall / ITIL | inferred |
| REMEDIATION-AUDIT-CHAIN-SPEC.md | Observatory / 03 Decisions and Documentation | owner-suggested (registry blend), audit trail inferred |
| SPARK-PLACEMENT-NOTE-2026-12.md | The Spark | summary; HUB.md conflict open (registry blend vs Spark HUB.md), not resolved |
