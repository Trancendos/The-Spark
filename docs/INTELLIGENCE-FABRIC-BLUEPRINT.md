# The Spark v0.3 — Intelligence Fabric Blueprint

## Governing equation

The Spark deliberately does **not** reduce foresight to a single opaque AI score.

`Proactive evidence + Probability factors -> Logic Cores -> Foresight`

The four outputs remain separately inspectable:

- **Probability** — how likely the event is under current evidence.
- **Accuracy / evidence confidence** — how well the claim is corroborated and validated.
- **Impact** — consequence if the event occurs.
- **Foresight score** — prioritisation score for a specified horizon; never presented as certainty.

## Runtime architecture

```mermaid
flowchart LR
  F[GitHub / GitLab / Bitbucket] --> E[Estate Discovery]
  E --> D[Repository Digital Twins]
  D --> S[Scanner + SBOM Fabric]
  S --> P[Proactive Management]
  P --> PF[Probability Factors]
  PF --> L[Logic Cores]
  L --> FM[Foresight Mainframe]
  FM --> I[Impfy Skill Orchestrator]
  I --> W[Isolated Repair Worktree]
  W --> V[Deterministic Validation]
  V --> G[Governance / Kanban]
  G --> PR[PR / MR / Code Insight]
  V --> IM[Immunity Engine]
  IM --> P
```

## Evidence architecture

```mermaid
flowchart TB
  SARIF[SARIF scanners] --> N[Normalizer]
  CDX[CycloneDX SBOM] --> N
  OSV[OSV advisories] --> N
  EPSS[FIRST EPSS] --> C[Context Graph]
  KEV[CISA KEV] --> C
  SCORE[OpenSSF Scorecard] --> C
  N --> C
  C --> LC[Logic Cores]
  LC --> FS[Foresight Store]
```

## Logic Core acceptance policy

A forecast may be high priority while still being low confidence. Those are different states.

Default legitimacy threshold:

- evidence strength >= 0.60,
- at least two independent sources,
- deterministic validation completed where technically possible,
- no unresolved contradictory evidence,
- resulting accuracy >= 0.75.

Anything below this threshold remains a hypothesis/watch item rather than being represented as fact.

## Autonomous worker model

The Spark worker queue is independent from GitHub Actions, GitLab CI and Bitbucket Pipelines. Forge-native CI may still be consumed as evidence, but it is not the control plane.

Priority classes:

1. observed exploitation / urgent validation,
2. active repair validation,
3. newly disclosed advisory re-evaluation,
4. estate scanning and systemic pattern analysis,
5. foresight and EOL/deprecation analysis,
6. maintenance and reporting.

## Zero-cost core

The mandatory runtime can be composed from Python/FastAPI, SQLite or PostgreSQL, Git, llama.cpp/GGUF, Trivy, OSV-Scanner, Gitleaks, Semgrep Community, Syft, Grype, Renovate and OpenSSF Scorecard. Commercial services remain optional adapters and must never become required to keep The Spark operational.
