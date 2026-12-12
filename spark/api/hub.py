"""Turing's Hub routes (SVC-API-HUB-001). Domain: hub. Separate router so the Hub can become
its own service without touching Spark's core routes."""
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from spark.services.hub_config import HubConfigError, load_hub_config
from spark.services.turings_hub import AUTONOMY_LEVELS, PROVIDER_POLICIES, provider_dicts, hub_blueprint, generic_identity_template, resolve_provider
from spark.services.model_router import RouteRequest as HubRouteRequest, route as hub_route
from spark.services.portable_envelope import PortableTurn, to_openai_chat, to_openai_responses, to_anthropic_messages

router = APIRouter()


class HubRouteAPIRequest(BaseModel):
    required_capabilities: list[str] = ["text"]
    local_first: bool = True
    require_zero_cost: bool = True
    allow_cloud: bool = False
    preferred_provider: str | None = None
    privacy_sensitive: bool = True

class IdentityBlueprintRequest(BaseModel):
    id: str
    display_name: str
    role: str
    domains: list[str] = []
    avatar_id: str | None = None
    preferred_capabilities: list[str] = ["text", "tools", "structured_output"]
    autonomy: str = "propose"
    provider_policy: str = "local_first"
    memory_scope: str = "profile"
    traits: dict[str, Any] = {}

    @field_validator("autonomy")
    @classmethod
    def _known_autonomy(cls, value: str) -> str:
        if value not in AUTONOMY_LEVELS:
            raise ValueError(f"autonomy must be one of {list(AUTONOMY_LEVELS)}")
        return value

    @field_validator("provider_policy")
    @classmethod
    def _known_provider_policy(cls, value: str) -> str:
        if value not in PROVIDER_POLICIES:
            raise ValueError(f"provider_policy must be one of {list(PROVIDER_POLICIES)}")
        return value

class PortableTurnRequest(BaseModel):
    identity_id: str
    user_input: str
    system_context: str = ""
    attachments: list[dict[str, Any]] = []
    tools: list[dict[str, Any]] = []
    required_capabilities: list[str] = ["text"]
    metadata: dict[str, Any] = {}

@router.get("/turings-hub")
def turings_hub_overview():
    return hub_blueprint()

@router.get("/turings-hub/identities")
def turings_hub_identities():
    try:
        config = load_hub_config()
    except HubConfigError as exc:
        raise HTTPException(503, f"hub config unavailable: {exc}")
    return {
        "source": config.source,
        "policy": asdict(config.policy),
        "identities": [{**asdict(i), "fingerprint": i.fingerprint} for i in config.identities],
    }

@router.get("/turings-hub/providers")
def turings_hub_providers():
    return {"providers": provider_dicts(), "policy": "local-first-zero-cost-by-default"}

@router.get("/turings-hub/providers/{provider_name}")
def turings_hub_provider(provider_name: str):
    provider = resolve_provider(provider_name)
    if not provider:
        raise HTTPException(404, "Provider not found")
    data = provider_dicts()
    return next(item for item in data if item["id"] == provider.id)

@router.post("/turings-hub/route")
def turings_hub_route(req: HubRouteAPIRequest):
    return hub_route(HubRouteRequest(
        required_capabilities=tuple(req.required_capabilities),
        local_first=req.local_first,
        require_zero_cost=req.require_zero_cost,
        allow_cloud=req.allow_cloud,
        preferred_provider=req.preferred_provider,
        privacy_sensitive=req.privacy_sensitive,
    ))

@router.post("/turings-hub/identities/blueprint")
def turings_hub_identity(req: IdentityBlueprintRequest):
    identity = generic_identity_template(
        req.id, req.display_name, req.role,
        domains=tuple(req.domains), avatar_id=req.avatar_id,
        preferred_capabilities=tuple(req.preferred_capabilities),
        autonomy=req.autonomy, provider_policy=req.provider_policy,
        memory_scope=req.memory_scope, traits=req.traits,
    )
    return {**asdict(identity), "fingerprint": identity.fingerprint}

@router.post("/turings-hub/translate")
def turings_hub_translate(req: PortableTurnRequest):
    turn = PortableTurn(
        identity_id=req.identity_id, user_input=req.user_input,
        system_context=req.system_context, attachments=req.attachments,
        tools=req.tools, required_capabilities=req.required_capabilities,
        metadata=req.metadata,
    )
    return {
        "canonical": turn.canonical(),
        "openai_chat": to_openai_chat(turn),
        "openai_responses": to_openai_responses(turn),
        "anthropic_messages": to_anthropic_messages(turn),
    }
