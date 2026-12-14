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

## 9. Documentation packs and the Knowledge Base (owner direction, 2026-12-13)

Each discovered Location, Sub-Location, Pillar or AI-tier record carries a documentation section tied to its framework. When the
framework pack is loaded, the Service Management Platform converts the record into a **Location Portfolio Documentation Pack**, and the
Knowledge Base shows each pack as a cross-link to its Location (and to its parent and children).

Built: `tools/portfolio_pack.py` (TOOL-PACK-001), fed by the resolver report.
- One pack per classified entity: `packs/<kind>/<id>/PACK.json` (pack id, version, revision, parent, section status) and `pack.md`
  (every framework section: the supplied text, or "Inherited from ...", or `TO CONFIRM`).
- A Knowledge Base index (`kb/INDEX.json`, `kb/INDEX.md`): each pack with its parent, children, completeness and open gaps.
  Unclassified items are listed, not packed.
- Never overwrites: if a pack exists and the text differs, the new text is written beside it as `pack.DRAFT-<hash>.md` for a human to
  merge; identical text is a no-op. Writes are atomic and kept inside the output folder.
- Optional section text comes from `<content>/<entity-id>/<SECTION-ID>.md`, so each Location's own documentation can be loaded into its pack.

Hand-off between Locations (no crossing): the Observatory produces packs and the index; the Knowledge Base Location displays them by reading
that folder through an interface. Not built yet: the Service Management Platform loader, the Knowledge Base screen, pack versioning rules beyond the draft file, and links
between packs for `depends_on` relationships.

Further questions: which Location hosts the Knowledge Base display (my suggestion: The Library, Knowledge pillar, with the Observatory as producer)? Should each pack also be filed into that Location's numbered Documentation folder in Drive?

## 10. Owner answers (DEC-019), the collector and the filing routes

Owner direction of 2026-12-14: The Observatory hosts discovery with the collectors as its Bots; The Library hosts the Knowledge Base display with the Observatory as producer; the collectors cover the whole ecosystem, not one domain or Location.

**Collector (`tools/observatory_collect.py`, TOOL-COLLECT-001).** Plain TCP connects from the standard library, no banner grabbing, no third-party scanner (so no licence question, unlike nmap or masscan). It reads a private targets file (copy `config/observatory-targets.example.json`; the real list of hosts stays out of this public repository) with three parts:
- `authorised`: the hosts and ranges the owner has approved. Anything outside is refused and reported, never probed. For the whole ecosystem the owner lists every domain and range here once.
- `targets`: declared services, each with an id, host, ports, and the labels the resolver uses (`pid`, `kind`, `sections`), parent and `depends_on`.
- `sweeps`: authorised ranges swept for hosts nobody declared. Hosts found this way become `net:<address>` observations with no labels, so the resolver leaves them unclassified rather than guessing. A probe cap (`--max-probes`) stops a bad file from hammering a network.

**Why the coverage report matters.** Earlier AI scans overstated what they covered, so the report is part of the result and not an extra. Each run states: targets declared, seen, not seen, refused as unauthorised, unresolved names, expected targets that were not seen, probes planned against probes done, and whether the numbers reconcile. `complete` means only that every planned probe got an answer. It does not mean the estate is mapped. Fixed wording lists what the tool cannot see: anything not declared or swept, services hidden by firewalls or by where the probe runs from, and protocol labels that are guesses from the port number. Nothing is written unless the whole run finished. A baseline file adds appeared and disappeared ids, which is the start of drift detection.

**Not yet verified.** The collector and its tests ran only against local loopback listeners in this session. It has not been run against the owner's real estate, which is only reachable from the owner's own network. The first real run should be read alongside a hand-made list of things known to exist.

**Filing routes (`tools/route_plan.py`, `config/filing-routes.json`).** The plan below only proposes destinations; nothing is moved. An item with no class, or documentation with no Location, is listed as unrouted with the reason.

| Class | Goes to |
|---|---|
| Documentation | the Location it describes |
| General files, not yet organised | DocUtari (PID-DOC) |
| Archives received | DocUtari unpacks them (the owner's working guess); parts are then routed again one by one |
| Artifacts (completed code segments) | The Artifactory (PID-ART) |
| Customer project pack (code, documentation, sign-off) | The Workshop (PID-WRK), held until signed off; it can send to and receive from GitHub, GitLab, Bitbucket and other git remotes |

Remote transfers are plain git remotes pushed from The Workshop. No hosted pipeline or workflow service is used.

**Approval and coverage (DEC-021, answered 2026-12-14).** The Observatory detects an item (Norman Hawkins) and relays it to Cornelius MacIntyre and the Prime in charge of that area. A governance review board then meets, and each specialist checks the item from their own subject: that it is compliant and works well enough for the platform. Everything must be detected, with no exclusions, so Sub-Location also covers Nodes. Until the board has reviewed an item it stays a proposal; the resolver and pack tools never register anything by themselves. The Master list spreadsheet is the source of truth for each Location's pillar and details.

## 11. Learning from scan errors (DEC-020)

Owner direction: where scans are unreliable, study them, gather more context and logs, learn from internal and external sources, raise accuracy and become predictive.

**What went wrong before (internal, from our own log).** Six failures are recorded in `config/scan-lessons.json`: a name match that counted a Location against the wrong folder (26 reported, 25 true), a partial read quoted as a whole, docs and config counted as code, one unreadable file aborting a scan, a checker that missed a network call, and two names that cleaned to the same folder and overwrote each other. Five have a guard (tests or built-in reporting); the name-matching guard is only partial.

**What others report (external; vendor documentation, so hints to test, not facts).** Firewalls, intrusion prevention and rate limits hide hosts and ports; some firewalls answer probes so that things that do not exist look alive; an inventory built from the scanner's own results looks nearly complete by construction, so coverage has to be judged against a separately made list; and infrequent scans leave stale inventory. Two of these are not yet fully guarded: the **false-alive** case (a bare TCP connect cannot tell a real service from a firewall that accepts connections, registered as open lesson L-008) and the single-vantage limit (partial).

**The ledger (`tools/scan_ledger.py`).**
- `record` appends one line per run to `logs/scan-ledger.jsonl` (append-only; recording the same run twice is a no-op). With a ground-truth file written by a person, it scores the run: recall against what is known to exist, what was missed, anything seen that is known not to exist, and extras that cannot be judged.
- `report` gives, per target over the last N runs: how often it was seen, how often its state flipped, and a smoothed chance of being missed next time. A target with fewer than 3 observations is not rated. A damaged ledger line is counted and reported, never dropped quietly.
- `check-lessons` fails if any lesson claims a guard that does not exist.

**What "predictive" means here, honestly.** These are frequency counts over recorded runs. They can flag a target that keeps flapping before it silently drops out of a map, and show a falling recall trend. They are not a forecasting model and say nothing until several runs exist. Staying ahead on threats comes from the existing dependency tracker (OSV and CISA KEV feeds); wiring those into the lessons register is a later step.

**Next, in order of value:** (1) the owner writes a first ground-truth list of things known to exist and known not to exist; (2) run the collector from a second vantage point and compare; (3) close L-008 with an optional protocol check for connects that should be a known service.
