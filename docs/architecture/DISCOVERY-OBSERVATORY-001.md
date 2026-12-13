# DISCOVERY-OBSERVATORY-001: network discovery, classified and managed from The Observatory

Status: DRAFT for owner review, 2026-12-13. Candidates are unverified until each passes `config/dependency-tracker.json`
(licences below are from my memory, not re-checked). Rules applied: zero cost, no CI pipelines or Workers, internal first,
archive not delete, everything logged, Locations do not cross each other.

## 1. What exists today (read from the code, not assumed)

| Piece | Where | What it really does |
|---|---|---|
| Service discovery | staged Infinity kernel `os/service-discovery.ts`, `microservices/service-registry.ts` | **Registration-based**: services register themselves, send heartbeats, expire by TTL; keeps a dependency graph and weighted routing. I found **no** network scanning, port probing or mDNS in it. A thing that never registers is invisible. |
| Asset and ITSM records | staged Infinity `backend/routers/assets.py`, `itsm.py`, `AssetRegistry.tsx` | Asset tags, relationships, lifecycle and maintenance records, a CMDB-style store. Entered or created through the API. |
| Fleet registry, CMDB audit, tier ceiling | this repo `spark/fleet/` | Registry of servers with evidence, an audit of an inventory against its owners, and the tier rule check. |
| Observatory | catalogue PID-OBS (Knowledge pillar, Prime Norman Hawkins, Orchestrator Cornelius) | Audit log and monitoring: omni-action auditing and an immutable log ledger. Its code path is `workers/monitoring/`. |

So "detect everything on the network" is not done yet; what exists is self-registration plus a store. The gap is the collector
and the classifier. This stretch adds the classifier.

## 2. Target flow (proposal)

```
Collectors (Bots/Workers, owned by The Observatory)   passive first, active only on ranges the owner authorises
   -> Observations (host, port, protocol, name, parent, depends_on, source, seen)
   -> Resolver (tools/entity_resolve.py): classify, find parent, fill framework top down, check tiers
   -> Proposals (never auto-registered)
   -> Approval by the responsible Prime (or the human, Tier 0)
   -> Registry + Observatory ledger entry (immutable); drift and new-item alerts afterwards
```

Boundaries: the Observatory owns the inventory view and the ledger. Each Location keeps its own data and is read through an
interface. Collectors are Bots of the Observatory's AI, so the hierarchy (1 Agent and 3 Bot types per AI) applies to them too.

## 3. Classification and top-down framework (built: TOOL-ENTITY-001)

`config/entity-frameworks.json` lists the sections each kind needs. Two nesting chains:
Ecosystem > Pillar > Location > Sub-Location, and Orchestrator > Prime > AI > Agent > Bot.

- **Kind:** explicit label first; else an ordered rule (`config/entity-discovery-rules.json`); else `unclassified`. Nothing is guessed.
- **Sub-Location:** anything running inside a known Location: a dependency, an app within an app, a node.
- **Top down:** a section can be `from` an ancestor's section. Example: a Sub-Location's "Zero-cost dependencies" is inherited from its
  Location's, which is inherited from the Ecosystem's. The tool reports each section as filled, inherited (and from where) or missing.
  This is how higher levels help fill in the map with precision, and it shows what a new item still needs.
- **Checks:** a missing parent; a child at or above its parent's tier (a Bot cannot manage an AI); an AI with more than 1 Agent or 3 Bot types.

Not yet built: the collectors, the identity and dedupe layer, the approval step, drift detection and the Observatory screen.

## 4. Collection sources (free candidates, to verify)

| Source | Finds | Notes |
|---|---|---|
| Self-registration and heartbeats (already in Infinity) | apps that opt in | zero cost, already written |
| Own stdlib TCP connect probe | open ports and banners on authorised ranges | no dependency; avoids tool licence questions |
| DNS-SD / mDNS (zeroconf libraries) | local services | licence to verify |
| Container and compose labels, process tables | apps inside hosts, Sub-Locations | local, read-only |
| Manifests and SBOMs (CycloneDX or SPDX; package files) | dependencies as Sub-Locations | feeds the CVE watch and the dependency tracker |
| OpenAPI documents and health endpoints | interfaces and versions | feeds LDS-07 Interfaces |
| Flow logs and passive capture (Zeek BSD, Suricata GPL, run as separate tools) | traffic relationships | optional, heavier |
| osquery (Apache) | host inventory | optional |
| nmap, masscan, RustScan | port and service scan | nmap's licence is custom and masscan is AGPL: check before adopting; the stdlib probe avoids the question |
| OSV database and OSV-Scanner (Apache) | known CVEs for what was found | Observatory Web mode; Offline mode uses a local cache |

## 5. Rules that keep it safe

1. Scan only ranges and hosts the owner has listed; log the authorisation. Unauthorised scanning of other people's networks can be illegal.
2. Probe gently (rate limits, no exploitation); discovery is not penetration testing, which stays with The Cryptex under its own rules.
3. Never store secrets found in banners; redact before the ledger.
4. Everything proposed, nothing auto-registered; every change goes to the immutable ledger; removals are archived, not deleted.
5. Offline and Local Online modes use local collectors and a local CVE cache; Web mode adds online CVE and threat research.

## 6. Identity, drift and confidence

A stable key per item (for example host + port + service name + parent) with a confidence level from its evidence; repeated sightings
raise it; an item that stops appearing is marked `missing`, not deleted. New unknown items raise a "shadow item" alert to the Prime.

## 7. Next steps

1. Owner decisions (below). 2. Build the stdlib collector as an Observatory Bot and feed `entity_resolve.py`.
3. Add the approval step and ledger write behind the existing tier rules. 4. An Observatory view of the map (Sub-Locations nested under
Locations, Locations under Pillars; gaps shown per level). 5. Extend the same resolver to Orchestrators, Primes, AIs, Agents and Bots from the fleet config.

## 8. Questions for the owner

1. Is The Observatory the right home for the discovery view, with the collectors as its Bots, or should collection sit with another Location (for example DevOcity) and the Observatory only record?
2. Which networks and hosts are authorised for scanning?
3. Who approves new items: the Prime of the Pillar they land in, or you for everything at first?
4. Should "Sub-Location" also cover Nodes found on the network, as you said earlier for the Sub-Locations folder?
