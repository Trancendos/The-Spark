<!-- GENERATED from config/split-map.json by spark.governance.splitmap; edit the JSON -->
# Repository split map

Map `CFG-SPLIT-001` v0.1.0, generated 2026-12-04.

docs/governance/REPO-SPLIT-DECISIONS.md in Tranc3 (decided 2026-10-16), mirrored in Drive as 03-REPO-SPLIT-MAP.md. Entries with source=owner-decided come from those documents; source=proposed are this repo's own placement proposals and need owner confirmation.

## Targets

### Infinity-Core (**to be created**)

| Path | Phase | Source | Note |
|---|---|---|---|
| `Dimensionals/` | now | owner-decided | merge with shared_core/ first; the two have diverged |
| `shared_core/` | now | owner-decided |  |
| `src/entities/` | now | owner-decided | with PLATFORM_ENTITIES.md |
| `src/errors/` | now | owner-decided |  |
| `src/observability/` | now | owner-decided | in-process Observatory API only; HTTP routes go later to the-observatory |

### Infinity-Portal (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-portal-service/` | now | owner-decided | portal side only |
| `workers/infinity-auth/` | now | owner-decided |  |

### Infinity-Gate (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-portal-service/` | later | owner-decided | gate_router and gate_routing_log, once separated from the portal |

### Infinity-One (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-one-service/` | now | owner-decided |  |
| `workers/users-service/` | now | owner-decided |  |

### Infinity-Bridge (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-bridge-service/` | now | owner-decided |  |

### Infinity-Shard (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-shards-service/` | later | owner-decided | imports src.database |
| `src/nanoservices/` | later | owner-decided | possibly |

### infinity-adminOS (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-admin-service/` | now | owner-decided |  |
| `src/admin_os/` | stays | owner-decided | api.py backup loop imports it directly |

### the-nexus (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/infinity-ws/` | now | owner-decided |  |
| `workers/nexus-ws-rs/` | now | owner-decided |  |
| `workers/sms-service/` | now | owner-decided |  |
| `workers/dimensional-nexus-service/` | now | owner-decided |  |
| `src/nexus/` | later | owner-decided | in-process callers: section7, cryptex, research |

### the-hive (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/hive-service/` | now | owner-decided |  |
| `workers/queue-service/` | now | owner-decided |  |
| `workers/cache-service/` | now | owner-decided |  |
| `workers/bullmq-queue-service/` | now | owner-decided |  |
| `workers/swarm-coordinator-service/` | now | owner-decided |  |
| `config/swarm/` | later | owner-decided | also read by scripts/swarm_runner.py and src/adaptive/proactive_orchestrator.py |

### the-library (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/library-service/` | now | owner-decided |  |
| `workers/search-service/` | now | owner-decided |  |
| `src/library/` | later | owner-decided | four in-process callers; reads gated by data classification the worker lacks |

### the-lighthouse (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/identity-service/` | now | owner-decided |  |

### the-observatory (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/audit-service/` | now | owner-decided |  |
| `workers/observatory/` | now | owner-decided |  |
| `workers/monitoring/` | now | owner-decided |  |
| `workers/analytics-service/` | now | owner-decided |  |

### luminous-mastermind-ai (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/model-router-service/` | now | owner-decided |  |
| `workers/litellm-service/` | now | owner-decided |  |
| `workers/langchain-integration-service/` | now | owner-decided |  |
| `workers/llamaindex-service/` | now | owner-decided |  |
| `workers/haystack-service/` | now | owner-decided |  |
| `workers/dspy-service/` | now | owner-decided |  |
| `workers/deepagents-orchestrator-service/` | now | owner-decided |  |
| `workers/gbrain-bridge/` | now | owner-decided |  |
| `workers/infinity-ai/` | later | owner-decided | imports src.ai_gateway and src.adaptive |
| `src/ai_gateway/` | later | owner-decided |  |
| `src/bio_neural/` | later | owner-decided |  |
| `spark/services/avatar_pipeline.py` | later | owner-decided | Cornelius avatar pipeline belongs to Luminous |
| `spark/services/embodied_ai.py` | later | proposed | embodied/avatar support; placement proposed with the avatar pipeline |

### The-Spark (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `src/mcp/` | later | owner-decided | 6,065 lines / 10 files; 22 Tranc3 importers change an import path only |

### DocUman (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `workers/files-service/` | now | owner-decided | pending owner confirmation of front-end/back-end layout |
| `workers/storage-service/` | now | owner-decided | pending owner confirmation of front-end/back-end layout |

### TownHall (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `src/townhall/` | later | owner-decided | moves as one unit with config/townhall and docs/services/the-town-hall; update scripts/check_duplicate_routers.py in the same change |
| `config/townhall/` | later | owner-decided |  |
| `docs/services/the-town-hall/` | later | owner-decided |  |

### TrancendosUniverse (exists)

| Path | Phase | Source | Note |
|---|---|---|---|
| `.pre-commit-config.yaml` | now | owner-decided |  |
| `.gitleaks.toml` | now | owner-decided |  |
| `.typos.toml` | now | owner-decided |  |
| `.editorconfig` | now | owner-decided |  |
| `.renovate.json` | now | owner-decided |  |
| `.githooks/` | now | owner-decided |  |
| `docs/governance/THE-FOUNDATION.md` | now | owner-decided |  |
| `config/estate/naming_conventions.md` | now | owner-decided |  |
| `docs/templates/` | now | owner-decided |  |

## Stays in Tranc3

- `train.py`
- `src/core/tranc3_inference.py`
- `src/training/`
- `rust_extensions/`
- `tranc3-bots/`
- `cloudflare/tranc3-ai/`
- `api.py`
- `src/compliance/`

## Locations with no target repository yet (code stays in Tranc3)

| Location | Starts at |
|---|---|
| Arcadia | `web/` |
| The Studio | `workers/the-studio/` |
| Sashas Photo Studio | `workers/sashas-photo-studio/` |
| TranceFlow | `workers/tranceflow/` |
| TateKing | `workers/tateking/` |
| Fabulousa | `workers/fabulousa-service/` |
| Imaginarium | `workers/imaginarium/` |
| The Digital Grid | `workers/the-grid/` |
| The Lab | `workers/the-lab/` |
| The Workshop | `deploy/forgejo/` |
| The Chaos Party | `workers/chaos-party/` |
| The Artifactory | `workers/artifactory-service/` |
| API Marketplace | `src/apimarket/` |
| Royal Bank of Arcadia | `workers/payments-service/` |
| Arcadian Exchange | `workers/orders-service/` |
| The Academy | `workers/the-academy/` |
| The Basement | `workers/basement/` |
| The Void | `workers/infinity-void/` |
| The Warp Tunnel | `workers/warp-tunnel/` |
| Cryptex | `workers/cryptex/` |
| The Ice Box | `workers/ice-box-service/` |
| Warp Radio | `workers/warp-radio/` |
| Section 7 | `workers/the-dutchy/` |
| The Citadel | `deploy/` |
| Think Tank | `src/quantum/` |
| Turing's Hub | `src/personality/` |
| ChronosSphere / ArcStream | `workers/cron-service/` |
| DevOcity | `workers/devocity/` |
| Tranquility | `workers/tranquility/` |
| I-Mind | `workers/imind/` |
| tAimra | `workers/taimra/` |
| VRAR3D | `workers/vrar3d/` |
| Resonate | `workers/resonate/` |

## This repository's own modules

Placement of this repository's own modules. 'core' stays; others are candidates to leave. Source for the Hub and avatar rows is REPO-SPLIT-DECISIONS.md section 2; the rest is proposed.

- **Core (stays):** `spark/scanners`, `spark/services/ingestion.py`, `spark/services/patterns.py`, `spark/services/validation.py`, `spark/services/ecosystems.py`, `spark/services/dependency_policy.py`, `spark/services/aibom.py`, `spark/services/immunity.py`, `spark/services/risk.py`, `spark/services/probability.py`, `spark/services/foresight.py`, `spark/services/logic_cores.py`, `spark/services/scheduler.py`, `spark/services/workspace.py`, `spark/services/github.py`, `spark/services/tool_catalog.py`, `spark/services/tool_governance.py`, `spark/fleet`, `spark/ai`
- **Turing's Hub:** `spark/services/turings_hub.py`, `spark/services/model_router.py`, `spark/services/providers.py`, `spark/services/portable_envelope.py`, `spark/api/hub.py` → Turing's Hub (no repository yet; stays in Spark until one exists)
- **Avatar / embodiment:** `spark/services/avatar_pipeline.py`, `spark/services/embodied_ai.py`, `spark/api/avatar.py` → luminous-mastermind-ai

## Rules

- history moves with the code (git filter-repo --path <dir>)
- Infinity-Core ships first: 50 of 90 workers import shared code
- nothing is deleted: legacy code is tagged (legacy-ts) or archived
- moved services return to docker-compose.production.yml as published images, not submodules
