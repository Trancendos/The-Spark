# The Spark — Enterprise research synthesis (September 2026)

## Product direction

The market has shifted beyond isolated SAST/SCA dashboards toward agentic remediation, dependency repair, software-supply-chain visibility, estate-level posture and governed developer workflows. The Spark should therefore remain vendor-neutral and local-first while adopting the strongest enterprise operating patterns.

## Competitive patterns to adopt

1. **Verified agentic repair** — Generated fixes must be re-scanned and regression-tested before a reviewable change is proposed.
2. **SBOM-first dependency posture** — retain component inventories and rescan them when advisory data changes, without requiring a full build.
3. **Estate-level risk** — aggregate trends, age, severity, recurrence, business criticality and project health across all repositories.
4. **Breaking-change remediation** — dependency updates are treated as engineering changes; repair compatibility failures before proposing promotion.
5. **Governed autonomy** — AI can investigate and propose by default; higher-risk actions require policy gates or human approval.
6. **Repository/provider independence** — GitHub, GitLab and Bitbucket are adapters, not architectural dependencies.
7. **PR/MR-native evidence** — publish concise findings, validation evidence and risk decisions into the host code-review surface.

## The Spark extensions created from this research

- Provider abstraction for GitHub, GitLab and Bitbucket.
- Ecosystem detection for Node.js/npm/pnpm/yarn, Maven, Gradle and Python.
- Dependency-policy profiles with cooldown/release-age controls and deterministic validation.
- Isolated clone/worktree manager for candidate repairs.
- Cross-repository systemic-pattern detection.
- Validation planner that derives build/test gates from the detected ecosystem.
- Curated tool catalog with trust/cost status instead of auto-installing arbitrary tools discovered in AI directories.

## AI-directory research stance

AI discovery directories such as There's An AI For That and Oceans of AI are useful as **discovery feeds**, not trusted package repositories. The Spark should ingest metadata about candidate tools, then gate them through licence, privacy, provenance, local/offline capability, security, maintenance and zero-cost checks before they become adapters. It must never automatically install or execute a newly discovered tool simply because it appears in a directory.

## Ecosystem-specific controls

### Node.js
- Require committed lockfiles for managed applications.
- Prefer frozen/reproducible installs (`npm ci`, equivalent pnpm/yarn modes).
- Use a minimum release age/cooldown before automatic adoption of newly published versions.
- Run OSV/SBOM plus package-native checks; preserve package provenance when available.

### Maven
- Build a complete dependency tree including transitives.
- Use checksum verification/trusted checksum controls where practical.
- Generate SBOMs and correlate advisories independently from CI.
- Treat repository/mirror provenance as part of supply-chain risk.

### Gradle
- Detect version catalogs, wrapper versions and dependency locks.
- Prefer Gradle dependency locking and dependency verification.
- Validate updates using the repository wrapper in an isolated workspace.

## Next-stage engineering

- Add scanner result parsers and a normalized finding interchange schema.
- Add SBOM persistence and continuous advisory re-evaluation.
- Add policy-as-code authorization for autonomous actions.
- Add forge-specific PR/MR writers for GitHub, GitLab and Bitbucket.
- Add event-independent scheduler/worker so scanning does not depend on GitHub Actions.
- Add an Impfy research/tool-evaluation skill that can nominate new OSS integrations but cannot self-authorize them.

## Additional enterprise and open-source findings

### JFrog
JFrog's 2026 direction treats packages, binaries, AI models, MCP servers and agent skills as governed supply-chain assets and is introducing policy-driven zero-touch remediation. The Spark should similarly inventory **AI assets and agent capabilities** alongside conventional dependencies, but retain a local/open implementation path.

### OX Security
OX demonstrates the value of reducing scanner noise through correlation, reachability/exploitability and SDLC context. The Spark's risk model should therefore evolve from severity-only scoring toward a context graph containing reachability, exposure, business criticality, provenance and recurrence.

### Legit Security
Legit's root-cause remediation concept validates The Spark's systemic-pattern direction: multiple findings should be traced back to shared choke points and corrected once at the source where possible. This maps directly to Root-Cause Clusters and the Immunity Engine.

### Sonatype
Sonatype's current supply-chain research stresses lifecycle modernization, approved catalogs and policy controls around AI-generated dependency changes. The Spark should track EOL/abandoned components and measure an `AI dependency policy violation rate`, not just current CVE count.

### DefectDojo
DefectDojo is a mature open-source reference for scanner ingestion, deduplication, remediation tracking and reporting. The Spark should support its formats/API as optional interoperability, while its own differentiator remains repair, validation, prevention and engineering memory.

### OpenSSF Scorecard
Scorecard provides open-source repository-health checks and supports GitLab as well as GitHub. It should become an optional posture adapter. Importantly, Scorecard itself describes results as heuristic signals rather than a security verdict; The Spark should retain provenance, freshness and confidence metadata for every posture signal.

## Architecture additions recommended for v0.3+

1. **Context Graph** — relationships among repo, dependency, vulnerability, call path, deployment, owner, business criticality, toolchain and historical incident.
2. **Root-Cause Clusters** — map many findings to one upstream remediation choke point.
3. **AI Bill of Materials** — inventory GGUF models, inference runtimes, prompts/skills, MCP servers, agent tools and their provenance.
4. **Software Factory Posture** — assess repository configuration, branch protections, CI/CD trust, release signing, dependency automation and secret controls separately from code vulnerabilities.
5. **Trusted Catalog** — approve dependencies/tools/models against licence, provenance, maintenance, privacy, security and cost policy before Impfy may use them.
6. **Continuous SBOM Re-evaluation** — advisory changes re-score stored SBOMs without rerunning repository builds.
7. **Evidence provenance** — scanner/tool version, timestamp, commit SHA, freshness and completeness attached to every finding and score.
