from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Iterable, Any
from spark.services.turings_hub import ProviderSpec, provider_catalog


@dataclass(frozen=True)
class RouteRequest:
    required_capabilities: tuple[str, ...] = ("text",)
    local_first: bool = True
    require_zero_cost: bool = True
    allow_cloud: bool = False
    preferred_provider: str | None = None
    privacy_sensitive: bool = True


@dataclass(frozen=True)
class RouteCandidate:
    provider_id: str
    score: float
    reasons: tuple[str, ...]
    protocol: str
    kind: str


def _eligible(p: ProviderSpec, req: RouteRequest) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    caps = p.capabilities.as_set()
    missing = set(req.required_capabilities) - caps
    if missing:
        return False, [f"missing capabilities: {', '.join(sorted(missing))}"]
    if req.require_zero_cost and not p.zero_cost_capable:
        return False, ["zero-cost policy excludes provider"]
    if not req.allow_cloud and not p.local:
        return False, ["cloud routes disabled"]
    if req.privacy_sensitive and not p.local and p.kind.value == "gateway":
        reasons.append("gateway requires downstream privacy policy validation")
    return True, reasons


def rank_routes(req: RouteRequest, providers: Iterable[ProviderSpec] | None = None) -> list[RouteCandidate]:
    candidates: list[RouteCandidate] = []
    for p in (provider_catalog() if providers is None else providers):
        ok, reasons = _eligible(p, req)
        if not ok:
            continue
        score = 50.0
        if p.local:
            score += 30.0 if req.local_first else 8.0
            reasons.append("local execution")
        if p.zero_cost_capable:
            score += 12.0
            reasons.append("zero-cost capable")
        if p.capabilities.mcp:
            score += 3.0
            reasons.append("MCP capable")
        if p.capabilities.structured_output:
            score += 2.0
        if req.preferred_provider and p.id == req.preferred_provider:
            score += 40.0
            reasons.append("explicit preference")
        candidates.append(RouteCandidate(p.id, score, tuple(reasons), p.protocol, p.kind.value))
    return sorted(candidates, key=lambda x: (-x.score, x.provider_id))


def route(req: RouteRequest) -> dict[str, Any]:
    ranked = rank_routes(req)
    return {
        "selected": asdict(ranked[0]) if ranked else None,
        "alternates": [asdict(x) for x in ranked[1:5]],
        "policy": asdict(req),
    }
