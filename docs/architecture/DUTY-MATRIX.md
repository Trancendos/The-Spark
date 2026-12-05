# Duty matrix (ARCH-DUTY-001, v0.1.0, DRAFT)

Purpose: say which platform owns which duty, so The Spark uses other platforms' services instead of
re-implementing them. Status of each row is stated honestly:

- **owner-stated (2026-12-04)**: said by the owner in this session.
- **documented**: found in Tranc3 docs I read (`PLATFORM_ENTITIES.md`, `docs/services/*/README.md`, `ISO27001_SOA.md`, `ACTION-BACKLOG.md`).
- **proposed**: my inference. Needs owner confirmation. No code has been moved on the strength of any proposed row.

| Duty | Owner platform | Basis | The Spark's role |
|---|---|---|---|
| MCP tool registry and tool access for AIs | **The Spark** | owner-stated; documented | owns it |
| API catalogue / API marketplace | **API Marketplace** (`PID-APM`, Drive `Financial/API Marketplace`; Prime Dorris Fontaine, Lead AI Solarscene; code in Tranc3 `src/apimarket/`, no target repo yet) | owner-stated | Spark consumes and lists marketplace APIs as MCP tools, and works closely with it |
| Login, authentication, token verification | **Infinity** (Portal / One / Gate) | owner-stated; documented | calls Infinity to verify a caller's identity and tier; never issues credentials |
| Identity / token genesis | **The Lighthouse** (probably) | owner-stated ("probably"); documented | consumer only |
| Fleet registry, licence/cost ledger, CMDB audit, CVE watch, SSRF guard, flag remediation, governance checkers | **Split; see Placement findings below** (CVE watch: Cryptex; SSRF guard: Guardian; cost: Royal Bank of Arcadia; licence checks and approval: Town Hall; audit trail: Observatory; registry: hybrid, with Spark keeping the client-facing catalogue per `HUB.md`; CMDB audit and remediation action: open) | owner-stated for CVE watch and SSRF; owner-suggested blend for the registry; inferred for the rest | read access and use, via an interface |
| Documentation and doc registry | **DocUman / The Library / Knowledge domain** (to be chosen) | owner-stated; proposed target | reads |
| Testing (all kinds: deterministic, adversarial, mutation) | **The Chaos Party** (`PID-TCP`; Lead AIs The Mad Hatter and Alice Dream; Prime The Dr.). It actions the tests, implements new ones, and manages their functions and features. Tests may be *held* at each Location in a "Chaos Node"; The Lab is code creation, not testing. | **owner-stated (2026-12-05)**; corrects the earlier "deterministic: The Lab" row, which was documented in Tranc3 docs but is superseded | holds its own tests in a Spark Chaos Node (`tests/`); does not run or schedule them itself; exposes them to The Chaos Party through an interface (not yet defined) |
| Penetration testing, integrity scanning | **Cryptex** (and Warp Tunnel, open question) | documented | none |
| Secrets | **The Void** | documented | none |
| Audit ledger | **The Observatory** | documented | emits events |
| Rollouts, DevOps | **DevOcity / The Workshop / Trancendos** | documented | none |
| Compliance | **The Town Hall** | documented | none |

## Placement findings (2026-12-04, after the owner's answers)

Owner statements: CVE watch belongs in **Cryptex**; the SSRF guard is **the Guardian's**; the ledger belongs in
**the Royal Bank of Arcadia** if it is what the owner thinks it is; the registry is either a **Dimensional** (shared
function), or in **The Town Hall** or **The Observatory**, or a blend. Evidence I found in the Tranc3 docs and tree:

| Piece | Finding | Recommended home | Confidence |
|---|---|---|---|
| CVE watch | Cryptex's Lead AI Renik does "Threat Intelligence, DDoS, CVE Scanning"; Patcher-Bot applies patches. | **Cryptex** | High (owner + docs agree) |
| SSRF guard | The Guardian (Marcus Magnolia) is Prime over Cryptex, The Void, The Lighthouse, The Warp Tunnel and The Ice Box. **`Dimensionals/url_validation.py` already exists** (SSRF checks that resolve every address and block 100.64.0.0/10; imported by 28 files). My `spark/fleet/ssrf.py` largely duplicates it. | **Guardian's domain, as an upgrade to `Dimensionals/url_validation.py`**, not a second copy. I would diff the two; the differences I know of are returning a pinned IP against DNS rebinding and unwrapping IPv4-mapped, NAT64 and 6to4 addresses. I have not checked whether Dimensionals handles those. | Medium |
| Ledger | My `spark/fleet/ledger.py` checks per-server **cost (USD/month) and licence evidence**. RBA's Treasurer watches resource usage for zero-cost operation; Ledger-Bot logs costs; The Actuary maps ROI. The **licence-evidence half** is compliance, which is Town Hall (the Auditor checks frameworks; Stamp-Bot signs certificates for approved tools). | **Royal Bank of Arcadia for cost; the licence and promotion checks split to Town Hall** | Medium. The owner said "if it is what I think it is": it is both a cost ledger and a licence/compliance gate. |
| Registry | `Dimensionals/registry.py` exists but is a **service-discovery registry** (health, capability routing), not an MCP fleet registry with states, tiers and write gates. Town Hall = governance and tool approval (Stamp-Bot). Observatory = audit log and monitoring. The Library = wiki. The Spark itself is "The MCP Skills Matrix". | **Hybrid.** Shared model and loader in Dimensionals; approval states and licence evidence owned by Town Hall; run-time health and the audit trail by The Observatory; The Spark only reads it. | Low to medium |
| Remediation engine | Flag rollback with an audit chain. Not named by the owner. Cryptex has Patcher-Bot; the audit chain is Observatory and Town Hall's Scroll-Bot ("unalterable logs"). | Open: Cryptex (action) with the audit chain in The Observatory | Low |
| CMDB audit, governance checkers | Not named by the owner. CMDB audit compares an inventory to its owners (Town Hall Auditor). The split-map and boundary checkers are architecture governance (Cornelius, Orchestrator tier). | Open | Low |

Caveat: the port and service names above come from `wiki-content/Strategy-matrix.md` and `CLAUDE.md`, which
Tranc3's own docs describe as partly aspirational. I did not verify which of these services run.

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

1. ~~Which repository is the API marketplace?~~ Answered 2026-12-05: the Drive folder `Financial/API Marketplace` (1NJLEOI-NAbFeBQiyrFd2nYKaR5O5b4PV). It holds LOCATION-PROFILE.md, an HTML brochure, `Trancendos_API_Marketplace_Local_v0.1.0.zip` and `..._Implementation_v0.2.0.zip` (zips not opened). Its stated purpose, "Central Integration Hub (APIs, Webhooks, OAuth)", with The Diplomat handling external handshakes and keys, overlaps Spark's client-access and credential concerns; the boundary between them is still to be drawn.
2. Confirm the registry blend above (Dimensional model, Town Hall approval, Observatory audit), and the ledger split (cost to RBA, licence checks to Town Hall).
3. Should the SSRF guard be merged into `Dimensionals/url_validation.py` rather than moved as a separate module?
4. Does the Spark's MCP tool registry keep a local copy of the fleet registry, or read it at run time?
5. Warp Tunnel versus Cryptex for integrity scanning (unchanged from the earlier question).
