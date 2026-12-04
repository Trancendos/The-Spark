"""FN-FLEET-REG-001 - MCP fleet registry and tier-aware tool authorisation.

States follow HUB.md: planned -> configured -> connected -> verified. A server is
never "available" merely because it is listed.

Tiers (lower number = more authority): 0 Human governance, 1 Orchestrator,
2 Prime, 3 AI, 4 Agent, 5 Bot / Service worker. A caller can never exceed the
authority of the tier above it, so write tools are limited to tier <= 3 and
additionally need an explicit human approval.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

STATES = ("planned", "configured", "connected", "verified")
SOURCE_KINDS = (
    "local_internal",
    "self_hosted_oss",
    "hosted_free",
    "hosted_paid",
    "source_available",
    "proprietary",
)
INTEGRATIONS = ("internal", "spark-adapter", "vendor-mcp")
MODES = ("offline", "local_online", "web")
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "mcp-fleet.json"
WRITE_MAX_TIER = 3


@dataclass(frozen=True)
class Evidence:
    grade: str = "none"  # primary (LICENSE file read) | secondary | none
    url: str | None = None
    checked_on: str | None = None


@dataclass(frozen=True)
class FleetServer:
    id: str
    name: str
    category: str
    role: str
    integration: str
    source_kind: str
    license: str
    cost_usd_monthly: float | None  # None = unknown, treated as non-zero
    state: str
    fallbacks: tuple[str, ...] = ()
    modes: dict = field(default_factory=dict)
    read_tools: tuple[str, ...] = ()
    write_tools: tuple[str, ...] = ()
    write_enabled: bool = False
    evidence: Evidence = Evidence()
    notes: str = ""

    @property
    def state_index(self) -> int:
        return STATES.index(self.state)


@dataclass(frozen=True)
class Fleet:
    meta: dict
    policy: dict
    roles: dict
    servers: dict  # id -> FleetServer

    def by_role(self, role: str) -> list[FleetServer]:
        return [s for s in self.servers.values() if s.role == role]


def _server(raw: dict) -> FleetServer:
    ev = raw.get("evidence") or {}
    if raw["state"] not in STATES:
        raise ValueError(f"{raw['id']}: unknown state {raw['state']!r}")
    if raw["source_kind"] not in SOURCE_KINDS:
        raise ValueError(f"{raw['id']}: unknown source_kind {raw['source_kind']!r}")
    if raw["integration"] not in INTEGRATIONS:
        raise ValueError(f"{raw['id']}: unknown integration {raw['integration']!r}")
    overlap = set(raw.get("read_tools", ())) & set(raw.get("write_tools", ()))
    if overlap:
        # A tool listed as both would be authorised as a read and skip every write gate.
        raise ValueError(f"{raw['id']}: tools listed as both read and write: {sorted(overlap)}")
    return FleetServer(
        id=raw["id"],
        name=raw["name"],
        category=raw["category"],
        role=raw["role"],
        integration=raw["integration"],
        source_kind=raw["source_kind"],
        license=raw["license"],
        cost_usd_monthly=raw.get("cost_usd_monthly"),
        state=raw["state"],
        fallbacks=tuple(raw.get("fallbacks", ())),
        modes=dict(raw.get("modes", {})),
        read_tools=tuple(raw.get("read_tools", ())),
        write_tools=tuple(raw.get("write_tools", ())),
        write_enabled=bool(raw.get("write_enabled", False)),
        evidence=Evidence(ev.get("grade", "none"), ev.get("url"), ev.get("checked_on")),
        notes=raw.get("notes", ""),
    )


class FleetConfigError(RuntimeError):
    """The fleet registry file is missing, unreadable or not valid JSON. Never an empty fleet."""


def load_fleet(path: str | Path | None = None) -> Fleet:
    target = Path(path or DEFAULT_PATH)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FleetConfigError(f"cannot load fleet registry {target.name}: {type(exc).__name__}") from exc
    servers: dict[str, FleetServer] = {}
    try:
        for raw in data["servers"]:
            server = _server(raw)
            if server.id in servers:
                raise ValueError(f"duplicate server id {server.id}")
            servers[server.id] = server
        sections = (data.get("meta", {}), data.get("policy", {}), data.get("roles", {}))
        if not all(isinstance(section, dict) for section in sections):
            raise FleetConfigError(f"fleet registry {target.name} is malformed: meta, policy and roles must be objects")
        return Fleet(*sections, servers)
    except (KeyError, TypeError, AttributeError) as exc:
        raise FleetConfigError(f"fleet registry {target.name} is malformed: {type(exc).__name__}: {exc}") from exc


def authorize(
    server: FleetServer, tool: str, *, actor_tier: int, human_approved: bool = False
) -> tuple[bool, str]:
    """Decide whether an actor of ``actor_tier`` may call ``tool`` on ``server``."""
    if isinstance(actor_tier, bool) or not isinstance(actor_tier, int) or not 0 <= actor_tier <= 5:
        return False, "invalid-tier"
    if server.state_index < STATES.index("configured"):
        return False, "server-not-configured"
    if tool in server.read_tools:
        return True, "read-allowed"
    if tool in server.write_tools:
        if not server.write_enabled:
            return False, "write-disabled"
        if server.state != "verified":
            return False, "write-requires-verified-server"
        if actor_tier > WRITE_MAX_TIER:
            return False, "tier-too-low-for-write"
        if not human_approved:
            return False, "human-approval-required"
        return True, "write-approved"
    return False, "unknown-tool"
