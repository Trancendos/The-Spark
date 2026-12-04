# Turing's Hub — Multi-Adaptive AI Fabric

## Goal

Turing's Hub is a generic identity, model and skill orchestration layer for 40+ AI identities. It prevents persona, skill, memory and avatar definitions from being locked to a particular model vendor or coding client.

## Canonical architecture

```mermaid
flowchart LR
  I[AI Identity / Persona] --> S[Skills + Policies]
  S --> C[Canonical Context Envelope]
  C --> R[Capability Router]
  R --> A[Provider Adapter Layer]
  A --> L[Local GGUF / Tranc3 / Ollama / LM Studio]
  A --> O[OpenAI]
  A --> AN[Anthropic Claude]
  A --> G[Gemini]
  A --> X[xAI Grok]
  A --> D[DeepSeek / Qwen]
  A --> OR[OpenRouter]
  S --> M[MCP / Tool Bus]
  M --> CC[Claude Code / Copilot / Kilo Code / other clients]
  R --> E[Evidence + Telemetry]
  E --> F[Foresight / Logic Cores / Governance]
```

## Critical design rule

**Identity is not a model.** An identity is a portable definition containing role, behavioural contract, domain focus, avatar, memory policy, skills and autonomy. A provider/model is only a runtime selected for a task.

This means Cornelius, Impfy, and the planned 40+ identities can move between local GGUF, Tranc3-native models, Claude, Gemini, Grok, DeepSeek, Qwen, OpenAI, OpenRouter or future providers without rewriting the identity.

## Portability contract

Every request enters a canonical `PortableTurn` envelope. Provider adapters translate that envelope to native/OpenAI-compatible/Anthropic/MCP formats. Provider-specific extensions are optional capability modules and cannot leak into the identity definition.

## Capability negotiation

The router selects by capability rather than brand:

- text / vision / audio / image / video
- tool calling
- structured output
- MCP
- streaming
- long context
- privacy/locality
- zero-cost availability
- model health and latency

Local and zero-cost routes win by policy unless the operator explicitly permits a cloud route.

## Client vs provider

Claude Code, Kilo Code and GitHub Copilot are treated as **agent/client surfaces**, not interchangeable model APIs. Turing's Hub integrates them through MCP, plugin/skill manifests or tool bridges. The underlying reasoning model can remain independently selectable where that client permits it.

## Tranc3 integration

Public Tranc3 architecture already exposes `src/ai_gateway`, personality profiles, an MCP registry and autonomous agents. Turing's Hub should live as the registry/control layer that binds these existing components rather than duplicating them.

Suggested Tranc3 target structure:

```text
src/turings_hub/
  identities/
  providers/
  protocols/
  skills/
  policies/
  routing/
  memory/
  telemetry/
  schemas/
```

and link to:

```text
src/ai_gateway/
src/personality/profiles/
src/mcp/
src/agents/
```

## Fluid routing

A task can transition between models safely:

```text
identity + task
  -> capability request
  -> local model attempt
  -> validate output contract
  -> fallback / specialist model if allowed
  -> normalize response
  -> deterministic validation
  -> memory/evidence commit
```

No raw hidden reasoning needs to be transferred. Only explicit working state, evidence, artifacts, tool results and decisions move between providers.

## Zero-cost policy

Default route order:

1. Tranc3 native model
2. llama.cpp / GGUF
3. Ollama / LM Studio local endpoint
4. free-tier/open-weight remote route when explicitly allowed
5. paid/BYOK vendor only through an operator exception

This means cloud providers are compatibility adapters, not runtime dependencies.

## Skills matrix dimensions

Every skill declares:

- required modalities/capabilities
- accepted protocols
- deterministic validation
- autonomy class
- read/write/tool permissions
- input/output schema
- evidence requirements
- provider portability level
- local-only/privacy requirement
- fallback eligibility
- cost ceiling
- latency/SLA class

## Dynamic learning without lock-in

Turing's Hub should learn **routing metadata**, not rewrite itself based on opaque model preferences. Useful adaptive signals include success rate by task class, validation pass rate, latency, context loss, tool-call reliability, cost, privacy class, and hallucination/contradiction rate.

The Foresight Mainframe can then predict which provider/model is likely to perform best for a future task while Logic Cores prevent weak telemetry from becoming an unjustified routing rule.
