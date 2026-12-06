from __future__ import annotations
from dataclasses import dataclass, asdict, field
from enum import StrEnum
from typing import Any
import hashlib
import json


class SurfaceKind(StrEnum):
    MODEL = "model"
    CODING_AGENT = "coding_agent"
    GATEWAY = "gateway"
    LOCAL_RUNTIME = "local_runtime"
    TOOL_CLIENT = "tool_client"


@dataclass(frozen=True)
class CapabilityProfile:
    text: bool = True
    vision: bool = False
    audio_in: bool = False
    audio_out: bool = False
    image_generation: bool = False
    video_generation: bool = False
    tools: bool = False
    structured_output: bool = False
    mcp: bool = False
    streaming: bool = True
    long_context: bool = False

    def as_set(self) -> set[str]:
        return {k for k, v in asdict(self).items() if v}


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    display_name: str
    kind: SurfaceKind
    protocol: str
    base_url: str | None
    local: bool
    zero_cost_capable: bool
    supports_byok: bool
    capabilities: CapabilityProfile
    notes: str = ""
    aliases: tuple[str, ...] = ()


AUTONOMY_LEVELS = ("observe", "propose", "constrained_execute", "approved_execute")  # names from config/governance.yaml
PROVIDER_POLICIES = ("local_first", "local_only", "cloud_allowed")


@dataclass(frozen=True)
class AIIdentityBlueprint:
    id: str
    display_name: str
    role: str
    domains: tuple[str, ...] = ()
    avatar_id: str | None = None
    preferred_capabilities: tuple[str, ...] = ("text", "tools", "structured_output")
    autonomy: str = "propose"
    provider_policy: str = "local_first"
    memory_scope: str = "profile"
    traits: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Validated here, not only in the config loader, so an identity built in code cannot carry a level or policy
        # that governance does not define.
        if self.autonomy not in AUTONOMY_LEVELS:
            raise ValueError(f"autonomy must be one of {AUTONOMY_LEVELS}")
        if self.provider_policy not in PROVIDER_POLICIES:
            raise ValueError(f"provider_policy must be one of {PROVIDER_POLICIES}")

    @property
    def fingerprint(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()[:24]


def provider_catalog() -> list[ProviderSpec]:
    """Provider surfaces supported by Turing's Hub.

    A provider is described by protocol and capabilities rather than hard-coded
    business logic. New providers can be added by manifest without changing the router.
    """
    openai_compat = CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, streaming=True, long_context=True)
    return [
        ProviderSpec("local-llamacpp", "llama.cpp / GGUF", SurfaceKind.LOCAL_RUNTIME, "openai-chat", "http://127.0.0.1:8080/v1", True, True, False, openai_compat, "Primary zero-cost local path", ("imfy", "gguf", "llama.cpp")),
        ProviderSpec("ollama", "Ollama", SurfaceKind.LOCAL_RUNTIME, "openai-chat", "http://127.0.0.1:11434/v1", True, True, False, openai_compat, "Optional local model manager", ("ollama-local",)),
        ProviderSpec("lmstudio", "LM Studio", SurfaceKind.LOCAL_RUNTIME, "openai-chat", "http://127.0.0.1:1234/v1", True, True, False, openai_compat, "Optional desktop local endpoint", ("lm-studio",)),
        ProviderSpec("openai", "OpenAI", SurfaceKind.MODEL, "openai-responses", "https://api.openai.com/v1", False, False, True, CapabilityProfile(text=True, vision=True, audio_in=True, audio_out=True, image_generation=True, tools=True, structured_output=True, streaming=True, long_context=True), aliases=("chatgpt", "gpt")),
        ProviderSpec("anthropic", "Anthropic Claude", SurfaceKind.MODEL, "anthropic-messages", "https://api.anthropic.com", False, False, True, CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, mcp=True, streaming=True, long_context=True), aliases=("claude",)),
        ProviderSpec("claude-code", "Claude Code", SurfaceKind.CODING_AGENT, "mcp-client", None, False, False, True, CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, mcp=True, streaming=True, long_context=True), "Treat as an agent/client surface, not just a model provider", ("claudecode",)),
        ProviderSpec("google", "Google Gemini", SurfaceKind.MODEL, "openai-chat+native", "https://generativelanguage.googleapis.com/v1beta/openai", False, True, True, CapabilityProfile(text=True, vision=True, audio_in=True, image_generation=True, tools=True, structured_output=True, streaming=True, long_context=True), aliases=("gemini",)),
        ProviderSpec("xai", "xAI Grok", SurfaceKind.MODEL, "openai-responses", "https://api.x.ai/v1", False, False, True, CapabilityProfile(text=True, vision=True, audio_in=True, audio_out=True, image_generation=True, video_generation=True, tools=True, structured_output=True, streaming=True, long_context=True), aliases=("grok", "qrok")),
        ProviderSpec("deepseek", "DeepSeek", SurfaceKind.MODEL, "openai-responses", "https://api.deepseek.com", False, False, True, CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, streaming=True, long_context=True), aliases=("deep-seek",)),
        ProviderSpec("qwen", "Qwen / Alibaba Model Studio", SurfaceKind.MODEL, "openai-chat+native", None, False, True, True, CapabilityProfile(text=True, vision=True, audio_in=True, tools=True, structured_output=True, streaming=True, long_context=True), aliases=("alibaba-qwen",)),
        ProviderSpec("openrouter", "OpenRouter", SurfaceKind.GATEWAY, "openai-chat", "https://openrouter.ai/api/v1", False, True, True, CapabilityProfile(text=True, vision=True, image_generation=True, tools=True, structured_output=True, streaming=True, long_context=True), "Gateway; underlying provider privacy/cost must still be evaluated", ("router",)),
        ProviderSpec("kilocode", "Kilo Code", SurfaceKind.CODING_AGENT, "multi-provider-client", None, False, True, True, CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, mcp=True, streaming=True, long_context=True), "Coding-agent client with many provider backends", ("kilo", "kilo-code")),
        ProviderSpec("github-copilot", "GitHub Copilot", SurfaceKind.CODING_AGENT, "plugin+mcp", None, False, False, True, CapabilityProfile(text=True, vision=True, tools=True, structured_output=True, mcp=True, streaming=True, long_context=True), "Integrate through skills/plugins/MCP rather than coupling to a model", ("copilot",)),
        ProviderSpec("tranc3", "Tranc3 Native Models", SurfaceKind.LOCAL_RUNTIME, "tranc3-native", None, True, True, False, CapabilityProfile(text=True, tools=True, structured_output=True, mcp=True, streaming=True), "Native zero-cost route into Tranc3's model/personality layer", ("tranc3-base", "tranc3-builder")),
    ]


def resolve_provider(name: str) -> ProviderSpec | None:
    key = name.strip().lower()
    for provider in provider_catalog():
        if key == provider.id.lower() or key == provider.display_name.lower() or key in {a.lower() for a in provider.aliases}:
            return provider
    return None


def generic_identity_template(identity_id: str, display_name: str, role: str, **kwargs: Any) -> AIIdentityBlueprint:
    """Create one of potentially many Turing's Hub identities without code changes."""
    return AIIdentityBlueprint(id=identity_id, display_name=display_name, role=role, **kwargs)


def hub_blueprint() -> dict[str, Any]:
    return {
        "name": "Turing's Hub",
        "purpose": "Portable registry and orchestration plane for AI identities, models, agents, avatars and tools.",
        "integration_target": "Tranc3/src/ai_gateway + Tranc3/src/personality/profiles + MCP registry",
        "identity_count_design_target": "40+",
        "principles": [
            "identity is independent from model provider",
            "skills are independent from client application",
            "capabilities are negotiated at runtime",
            "local/open models are preferred under the zero-cost policy",
            "paid/cloud routes are optional and policy-gated",
            "all provider-specific features remain behind adapters",
            "session state uses a canonical internal envelope",
            "tool execution is capability- and policy-gated",
            "provider changes never rewrite persona or skill definitions",
        ],
        "canonical_layers": [
            "identity", "skills", "context", "memory", "capability_contract", "router", "provider_adapter", "tool_bus", "evidence", "governance"
        ],
    }


def provider_dicts() -> list[dict[str, Any]]:
    result = []
    for p in provider_catalog():
        d = asdict(p)
        d["kind"] = p.kind.value
        d["capability_names"] = sorted(p.capabilities.as_set())
        result.append(d)
    return result
