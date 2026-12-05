"""Load Turing's Hub identities and policy from YAML or JSON (SVC-HUB-CONFIG-001).

``config/turings-hub.example.yaml`` promised that identities could be added "without changing Python code",
but nothing read it. This loader makes that true: it validates the file and returns portable
``AIIdentityBlueprint`` objects. A local ``config/turings-hub.yaml`` (not committed) takes precedence over the
example. Bad configuration raises ``HubConfigError`` naming the identity and field; it never half-loads.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from spark.services.turings_hub import AIIdentityBlueprint, CapabilityProfile

ROOT = Path(__file__).resolve().parents[2]
LOCAL_PATH = ROOT / "config" / "turings-hub.yaml"
EXAMPLE_PATH = ROOT / "config" / "turings-hub.example.yaml"

AUTONOMY_LEVELS = ("observe", "propose", "constrained_execute", "approved_execute")
PROVIDER_POLICIES = ("local_first", "local_only", "cloud_allowed")
KNOWN_CAPABILITIES = {f.name for f in fields(CapabilityProfile)}
_IDENTITY_FIELDS = {f.name for f in fields(AIIdentityBlueprint)}
_TUPLE_FIELDS = ("domains", "preferred_capabilities")


class HubConfigError(ValueError):
    pass


@dataclass(frozen=True)
class HubPolicy:
    name: str = "Turing's Hub"
    default_policy: str = "local_first"
    allow_cloud: bool = False
    require_zero_cost: bool = True
    privacy_sensitive: bool = True


@dataclass(frozen=True)
class HubConfig:
    policy: HubPolicy
    identities: tuple[AIIdentityBlueprint, ...]
    source: str


def _read(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:  # unreadable, or not UTF-8 text
        raise HubConfigError(f"cannot read hub config {path.name}: {type(exc).__name__}") from exc
    try:
        if path.suffix == ".json":
            return json.loads(text)
        import yaml  # PyYAML (MIT). JSON is accepted too, so the loader still works if YAML is unavailable.
        return yaml.safe_load(text)
    except ImportError as exc:
        raise HubConfigError("PyYAML is not installed; use a .json hub config or install pyyaml") from exc
    except Exception as exc:  # yaml.YAMLError / json.JSONDecodeError
        raise HubConfigError(f"hub config {path.name} is not valid: {exc}") from exc


def _identity(raw: Any, index: int) -> AIIdentityBlueprint:
    if not isinstance(raw, dict):
        raise HubConfigError(f"identities[{index}] must be a mapping")
    ident = str(raw.get("id", "")).strip()
    label = ident or f"#{index}"
    for required in ("id", "display_name", "role"):
        if not str(raw.get(required, "")).strip():
            raise HubConfigError(f"identity {label}: missing '{required}'")
    unknown = set(raw) - _IDENTITY_FIELDS
    if unknown:
        raise HubConfigError(f"identity {label}: unknown field(s) {sorted(unknown)}")
    data = dict(raw)
    for name in _TUPLE_FIELDS:
        if name in data:
            if not isinstance(data[name], (list, tuple)):
                raise HubConfigError(f"identity {label}: '{name}' must be a list")
            data[name] = tuple(str(v) for v in data[name])
    bad = set(data.get("preferred_capabilities", ())) - KNOWN_CAPABILITIES
    if bad:
        raise HubConfigError(f"identity {label}: unknown capability {sorted(bad)}; known: {sorted(KNOWN_CAPABILITIES)}")
    if data.get("autonomy", "propose") not in AUTONOMY_LEVELS:
        raise HubConfigError(f"identity {label}: autonomy must be one of {AUTONOMY_LEVELS}")
    if data.get("provider_policy", "local_first") not in PROVIDER_POLICIES:
        raise HubConfigError(f"identity {label}: provider_policy must be one of {PROVIDER_POLICIES}")
    return AIIdentityBlueprint(**data)


def load_hub_config(path: Path | None = None) -> HubConfig:
    target = path or (LOCAL_PATH if LOCAL_PATH.exists() else EXAMPLE_PATH)
    doc = _read(target)
    if not isinstance(doc, dict):
        raise HubConfigError(f"hub config {target.name} must be a mapping")
    hub = doc.get("hub") or {}
    if not isinstance(hub, dict):
        raise HubConfigError("'hub' must be a mapping")
    allowed = {f.name for f in fields(HubPolicy)}
    unknown = set(hub) - allowed
    if unknown:
        raise HubConfigError(f"hub: unknown field(s) {sorted(unknown)}")
    raw_identities = doc.get("identities") or []
    if not isinstance(raw_identities, list):
        raise HubConfigError("'identities' must be a list")
    identities = [_identity(item, i) for i, item in enumerate(raw_identities)]
    ids = [i.id for i in identities]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        raise HubConfigError(f"duplicate identity id(s): {dup}")
    return HubConfig(HubPolicy(**hub), tuple(identities), target.name)
