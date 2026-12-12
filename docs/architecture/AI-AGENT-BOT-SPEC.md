# AI / Agent / Bot specification derived from the JD portfolio (ARCH-AAB-001, v0.1.0, DRAFT)

Specification only. **No AI, agent or bot has been created, deployed or registered.** AIs are separate
repositories per the owner's rule; this session's GitHub access covers only `Trancendos/The-Spark`, so
creating those repositories needs the owner's go-ahead and an access route.

## Rules applied

- Hierarchy: Tier 0 human, 1 Orchestrator, 2 Prime, 3 AI, 4 Agent, 5 Bot. Nothing outranks its parent.
- One AI manages 1 Agent and 3 Bot types. The agent and bot types come from the orchestrator's templates and
  must match the AI's directive.
- Each portfolio role (`JOB-DESCRIPTION-PORTFOLIO.md`) keeps its human Tier 0 holder. The AI **supports**; it does
  not hold the role.
- Where a Location already has a Lead AI in `LOCATION-CATALOGUE.md`, that AI is reused. No new persona names are
  invented here; new AIs are listed as `NEW-<role>` placeholders for the owner to name.

## Proposed assignments

Agent = low-level AI with simpler functions. Bot = simple repeatable task. All items are proposed.

| Portfolio ID | Supporting AI (Tier 3) | Prime (Tier 2) | Agent (Tier 4) | Bot types (Tier 5, three) |
|---|---|---|---|---|
| PORT-JD-001 ISMS | Tristuran (existing, The Town Hall) | Cornelius MacIntyre is orchestrator; Prime TBC | Control-mapping agent | SoA drift checker, risk-register staleness checker, review-reminder bot |
| PORT-JD-002 DPO | NEW-privacy | The Guardian | DSR-deadline agent | ROPA gap checker, DSR clock bot, DPA-expiry bot |
| PORT-JD-003 CISO | Renik (existing, Cryptex) | The Guardian | Vulnerability-triage agent | CVE feed bot, patch-exception expiry bot, pen-test scope reminder bot |
| PORT-JD-004 CAB | Kitty (existing, DevOcity) | Trancendos | Change-classification agent | Rollback-plan presence bot, CAB agenda bot, PIR reminder bot |
| PORT-JD-005 Engineering | Slime (existing, The Lab) | The Dr. | Secure-SDLC review agent | Test-gate bot, dependency-update bot, evidence-collector bot |
| PORT-JD-006 AI Governance | Samantha Turing (existing, Turing's Hub) | Cornelius MacIntyre (orchestrator) | Model-card agent | AIBOM freshness bot, risk-tier checker, AI-incident forwarder bot |
| PORT-JD-007 HR | Elouise (existing, I-Mind) or NEW-people | Savania | Onboarding/offboarding agent | Training-attestation reminder bot, joiner-leaver trigger bot, record-retention bot |
| PORT-JD-008 Finance | Dorris Fontaine (Prime, Royal Bank of Arcadia lead) | Dorris Fontaine | Close-checklist agent | Spend-threshold bot, SoD check bot, invoice-matching bot |
| PORT-JD-009 Legal | NEW-legal | none yet (**Prime gap**) | Contract-intake agent | Renewal-date bot, OSS-licence checker, signature-authority checker |
| PORT-JD-010 Procurement | NEW-procurement | Dorris Fontaine | Supplier-due-diligence agent | Approved-vendor-list bot, DPA/SCC tracker, renewal bot |
| PORT-JD-011 H&S | none until the owner decides | Savania | none | none |
| PORT-JD-012 IT Ops | Trancendos (Prime, The Citadel lead) | Trancendos | Asset-inventory agent | Backup-verification bot, patch-cadence bot, SaaS-admin review bot |
| PORT-JD-013 Data Governance | Gary Glowman (existing, The Basement) | Norman Hawkins | Classification/retention agent | Retention-expiry bot, data-owner-missing bot, deletion-evidence bot |

Counts: 12 rows have one agent plus 3 bot types (12 agents, 36 bot types); PORT-JD-011 has none. Of the 12:
6 reuse an existing Lead AI (001, 003, 004, 005, 006, 013); 3 need a new AI (002 privacy, 009 legal, 010
procurement); 1 (007) can reuse Elouise or get a new AI; 2 (008, 012) name a Prime in the AI slot. Whether a Prime may
directly manage an agent and 3 bots is an owner decision, because the rule says an AI manages them.

## Zero-cost and validation

Every bot above is a scheduled check over data the platform already holds, so none needs a paid service. The
Cloudflare/GitHub Actions routes are excluded by standing preference; scheduling uses the platform's own
scheduler (ChronosSphere's function). Before any is built, each needs a Product/Function ID and an entry in the
zero-cost inventory (`config/zero-cost-inventory.json`).

## Offline / local-online / web modes

Not specified here. Each AI needs the three-mode definition (offline local, local online, web) written per AI at
build time; the portfolio JDs say nothing about it.
