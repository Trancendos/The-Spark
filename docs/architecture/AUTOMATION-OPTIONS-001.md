# AUTOMATION-OPTIONS-001: what can speed up and automate the filing, and what is worth doing

Status: DRAFT for owner review, 2026-12-13. Everything below is a candidate. Nothing is adopted until its
licence and cost are verified in `config/dependency-tracker.json` (a "candidate" here is not a verified entry).
Written from my own knowledge in this session; I did not re-check licences or versions online, so each
licence below is "believed, to verify". Rules applied: zero cost, no GitHub Actions / workflows / pipelines,
no Cloudflare Workers, internal solutions first, copies never deletes, everything logged.

## 1. The bottleneck, stated plainly

Filing is slow because the Drive connector can only create one new file per call, up to about 7 MB, and cannot
move or rename anything. Thousands of small files cannot be filed that way. The fix is to build the finished
tree on disk first and move it in bulk, not to file item by item.

## 2. Done now: TOOL-TREE-001 (`tools/location_tree.py`)

Builds each Location's populated tree from the staged code, the extracted packs and the generated profile, skips
secret-like names, writes a sha256 manifest per Location, and packs upload-sized parts. Populated only: no empty
folders (DEC-018). Real run on the staged data (output in the private scratchpad, not in the repo): 10,728 files,
3 secret-like files skipped, 61 Location nodes, 50 archive parts. Honest limits: 18 top-level groups are not yet
mapped to a PID (listed as unassigned, not guessed) and 2 parts exceed 6 MB because of single large files.

## 3. Templates and reusable code that would save the most time

| Need | Candidate (free, believed licence) | Use here |
|---|---|---|
| Same layout and starter files for every Location, Sub-Location, Node, AI repo and app repo | Copier (MIT) or Cookiecutter (BSD); or our own stdlib generator (already: `location_docs.py`, `location_tree.py`) | One template per tier object, generated from `config/location-doc-standard.json`; versioned so every Location can be re-synced when the template changes |
| Service/component catalogue with owners, relations and docs | Backstage catalog format (Apache-2.0), used as plain YAML descriptors only (not the full portal) | One `catalog-info`-style file per Location, Sub-Location and AI; gives the Product/Service/Function IDs a standard home |
| Docs site per Location with search | MkDocs (BSD) or Docusaurus (MIT) | Render `Documentation/` locally and offline; no hosting cost if served from Drive/own host |
| Architecture diagrams as text | Mermaid (MIT), PlantUML (GPL, run as a separate tool), Structurizr DSL (C4) | C4 and topology diagrams kept as text beside the code, so they are versioned and diffable |
| Decision records | ADR files (log4brains MIT, or plain Markdown) | `OWNER-DECISIONS.md` already works; per-Location ADRs follow the same table |
| API contracts and events | OpenAPI and AsyncAPI (Apache-2.0 specs) | The Interfaces section (LDS-07) becomes machine-checkable between Locations |
| Bulk Drive sync | rclone (MIT) on the owner's machine, or Drive for desktop | Sync `tree_out` into Drive in one operation. Needs the owner's computer: the connector cannot do this |
| Software bill of materials, vulnerability and licence data | CycloneDX / SPDX (open specs), OSV database and OSV-Scanner (Apache-2.0), pip-audit (Apache-2.0), Trivy (Apache-2.0), gitleaks (MIT), Semgrep CE (LGPL, separate process) | Feeds the CVE management and zero-cost validation tracker; run locally, no CI service |
| Dependency update automation | Renovate is AGPL and needs self-hosting; Dependabot is GitHub-bound (excluded) | Prefer our own `dependency_tracker.py --refresh` plus OSV lookups on a local schedule |

## 4. Automation that fits the model (proactive, internal, no CI service)

1. **Local scheduler** (cron or systemd timer, or a Bot/Worker in the Trancendos tier) runs the existing tools:
   dependency tracker refresh, CVE lookups against OSV, `location_docs.py audit`, `incoming_xref.py`, `location_tree.py`.
   Each run appends to `logs/ACTIVITY-LOG.md`. This is the internal replacement for pipelines.
2. **Incoming watcher**: a Bot per Location watches `Processing/Incoming`, classifies by the placement rules,
   proposes a move into the numbered Documentation folders or Application, and a human or the Prime approves.
   Processed items go to `Archive` (never deleted).
3. **Drift checks**: compare each Location's files against its `FILING-MANIFEST.json` hashes to detect changes,
   missing files and duplicates; report, never auto-delete.
4. **Template sync**: when a template changes, regenerate and diff against each Location, then open a proposal
   (a file in `Incoming`), not an overwrite.
5. **Hierarchy guard**: the tier ceiling (Bot below Agent below AI below Prime below Orchestrator) is already
   checked by `tier_ceiling`; extend it to cover every new generated role.

## 5. The "quantum, DNA, genetic, liquid" ideas: what is real and what is a metaphor

| Idea | What is real and useful | What it is not |
|---|---|---|
| Quantum | Post-quantum cryptography is real: NIST standardised ML-KEM and ML-DSA (FIPS 203 and 204, 2024). Open implementations exist (liboqs, MIT). Worth planning for in The Cryptex and in signing of manifests. Quantum-inspired optimisation (simulated annealing) runs on ordinary CPUs | Running workloads on quantum computers: no practical benefit for this platform today, and not free |
| DNA / genetic | Content-addressed, hash-chained history (as git does) gives every file a verifiable lineage: that is the "DNA" of an artefact and is already in the manifests. Genetic or evolutionary search is a real optimisation technique for tuning rules, layouts and schedules; can be written in plain Python | Biological DNA storage: not a software choice |
| Liquid / fluidic | Config-driven, re-flowable layouts and templates (low-code to no-code): pages, cards and widgets defined as data and re-rendered. Liquid neural networks exist as research and small models; worth tracking for offline Local mode, not a dependency yet | A product to install today |
| Adaptive / smart | Rule learning from owner corrections (the placement and xref rules already do this by being data files); small local models via a local runtime for Offline and Local Online modes | Hidden self-modifying code: not allowed under the log-everything rule |
| Nano-service / plug and play | One small service per function with a manifest, an interface contract and a health check; install by dropping a descriptor | A single large service |

## 6. Recommended order

1. Finish the PID mapping for the 18 unassigned groups (owner review of the 20 low-confidence assignments).
2. Get the owner's machine to run rclone once to push `tree_out` into the Drive Location folders (fast and complete),
   or file the parts into each `Processing/Incoming` through the connector (slower, about 50 calls).
3. Add the template generator and per-Location catalogue descriptors; verify each candidate in the tracker first.
4. Stand up the local scheduler and the Incoming watcher.
5. Review post-quantum signing of manifests when The Cryptex work starts.

## 7. Questions for the owner

1. May I upload the part archives into each Location's `Processing/Incoming` now (private to your Drive, new files only)?
2. Can you run rclone (or Drive for desktop) on your computer for the bulk push, or should I use the connector only?
3. Which of Copier, Backstage-style descriptors and MkDocs do you want piloted first?
