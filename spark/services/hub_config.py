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
    ident_raw = raw.get("id")
    ident = ident_raw.strip() if isinstance(ident_raw, str) else ""
    label = ident or f"#{index}"
    for required in ("id", "display_name", "role"):
        value = raw.get(required)
        if not isinstance(value, str) or not value.strip():
            raise HubConfigError(f"identity {label}: '{required}' must be a non-blank string")
    unknown = {str(k) for k in raw} - _IDENTITY_FIELDS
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
    try:
        json.dumps(data, sort_keys=True)  # the fingerprint serialises the whole identity; reject dates and other non-JSON values now
    except (TypeError, ValueError) as exc:
        raise HubConfigError(f"identity {label}: values must be plain text, numbers, lists or mappings ({type(exc).__name__})") from None
    return AIIdentityBlueprint(**data)


def load_hub_config(path: Path | None = None) -> HubConfig:
    try:
        target = path or (LOCAL_PATH if LOCAL_PATH.exists() else EXAMPLE_PATH)
    except OSError as exc:
        raise HubConfigError(f"cannot inspect hub config location: {type(exc).__name__}") from None
    doc = _read(target)
    if not isinstance(doc, dict):
        raise HubConfigError(f"hub config {target.name} must be a mapping")
    hub = doc["hub"] if doc.get("hub") is not None else {}
    if not isinstance(hub, dict):
        raise HubConfigError("'hub' must be a mapping")
    allowed = {f.name for f in fields(HubPolicy)}
    unknown = {str(k) for k in hub} - allowed
    if unknown:
        raise HubConfigError(f"hub: unknown field(s) {sorted(unknown)}")
    defaults = HubPolicy()
    for key, value in hub.items():
        if not isinstance(value, type(getattr(defaults, key))):
            raise HubConfigError(f"hub: '{key}' must be {type(getattr(defaults, key)).__name__}")
    raw_identities = doc["identities"] if doc.get("identities") is not None else []
    if not isinstance(raw_identities, list):
        raise HubConfigError("'identities' must be a list")
    identities = [_identity(item, i) for i, item in enumerate(raw_identities)]
    ids = [i.id for i in identities]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        raise HubConfigError(f"duplicate identity id(s): {dup}")
    return HubConfig(HubPolicy(**hub), tuple(identities), target.name)
