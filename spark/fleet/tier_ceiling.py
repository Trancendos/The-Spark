"""FN-FLEET-TIER-001 - capability ceilings per tier, and who may amend whom.

Standard library only; no I/O (the policy is plain data, loaded by the caller).

Rules this module enforces (from the owner's hierarchy):
  * Tiers: 0 Human, 1 Orchestrator, 2 Prime, 3 AI, 4 Agent, 5 Bot / Worker.
  * Every tier has a *marker*: the highest capability level an entity of that tier can ever hold.
    Markers strictly decrease down the hierarchy, so a Bot can never pass the Agent marker, an Agent
    never the AI marker, an AI never the Prime marker, a Prime never the Orchestrator marker.
  * Higher tiers may amend and enhance lower tiers (add skills, raise level) - but only up to the
    *target's own tier marker*, never above the grantor's own level, and never by changing the
    target's tier (no promoting a Bot to an Agent by amendment).
  * Templates for Bots and Workers are modifiable. A modification never edits in place: it returns a
    new revision plus the previous revision for the archive (nothing is deleted).
  * An AI manages at most 1 Agent and 3 Bot types; those types must match the AI's function.

A refusal is a reason code, never an exception, so callers can log it.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

TIER_NAMES = {0: "Human", 1: "Orchestrator", 2: "Prime", 3: "AI", 4: "Agent", 5: "Bot"}
DEFAULT_MARKERS = {1: 100, 2: 80, 3: 60, 4: 40, 5: 20}  # tier 0 (human) is not capped
MAX_AGENTS_PER_AI = 1
MAX_BOT_TYPES_PER_AI = 3
MAX_SKILLS = 64


class PolicyError(ValueError):
    """The ceiling policy is malformed."""


@dataclass(frozen=True)
class Policy:
    markers: dict[int, int]

    def marker(self, tier: int) -> int | None:
        return None if tier == 0 else self.markers[tier]


def parse_policy(raw: dict | None = None) -> Policy:
    """Validate a policy. Markers must cover tiers 1-5 and strictly decrease with tier number."""
    markers = dict(DEFAULT_MARKERS) if raw is None else {}
    if raw is not None:
        src = raw.get("markers") if isinstance(raw, dict) else None
        if not isinstance(src, dict):
            raise PolicyError("policy needs a 'markers' object")
        for k, v in src.items():
            if not str(k).isdigit() or isinstance(v, bool) or not isinstance(v, int) or v <= 0:
                raise PolicyError(f"marker {k!r}: need tier number and a positive integer")
            markers[int(k)] = v
    if sorted(markers) != [1, 2, 3, 4, 5]:
        raise PolicyError("markers must cover exactly tiers 1-5")
    for upper, lower in ((1, 2), (2, 3), (3, 4), (4, 5)):
        if markers[upper] <= markers[lower]:
            raise PolicyError(f"tier {lower} marker must be below tier {upper} marker")
    return Policy(markers)


@dataclass(frozen=True)
class Entity:
    id: str
    tier: int
    level: int
    function: str  # e.g. "security", "finance"; must match for management
    skills: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Template:
    id: str
    tier: int  # 4 or 5
    function: str
    level: int
    skills: frozenset[str] = frozenset()
    revision: int = 1


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    template: Template | None = None  # the new revision
    archived: Template | None = None  # the previous revision, to be archived, never deleted


def _tier_ok(t: object) -> bool:
    return isinstance(t, int) and not isinstance(t, bool) and 0 <= t <= 5


def check_entity(policy: Policy, entity: Entity) -> tuple[bool, str]:
    """An entity must not hold a level above its own tier's marker."""
    if not _tier_ok(entity.tier):
        return False, "invalid-tier"
    cap = policy.marker(entity.tier)
    if cap is not None and entity.level > cap:
        return False, f"level-above-{TIER_NAMES[entity.tier].lower()}-marker"
    if entity.level < 0:
        return False, "negative-level"
    return True, "ok"


def may_amend(policy: Policy, grantor: Entity, target_tier: int, new_level: int, *, tier_change: bool = False) -> tuple[bool, str]:
    """May ``grantor`` set a target of ``target_tier`` to ``new_level``?"""
    if not _tier_ok(grantor.tier) or not _tier_ok(target_tier):
        return False, "invalid-tier"
    ok, why = check_entity(policy, grantor)
    if not ok:
        return False, f"grantor-invalid:{why}"
    if tier_change:
        return False, "tier-change-forbidden"  # amendment can never promote across the marker
    if target_tier == 0 or grantor.tier >= target_tier:
        return False, "grantor-must-outrank-target"
    if isinstance(new_level, bool) or not isinstance(new_level, int) or new_level < 0:
        return False, "invalid-level"
    if new_level > policy.markers[target_tier]:
        return False, f"above-{TIER_NAMES[target_tier].lower()}-marker"
    if grantor.tier != 0 and new_level > grantor.level:
        return False, "above-grantor-level"
    return True, "ok"


def modify_template(
    policy: Policy,
    grantor: Entity,
    template: Template,
    *,
    add_skills: frozenset[str] = frozenset(),
    remove_skills: frozenset[str] = frozenset(),
    new_level: int | None = None,
    new_tier: int | None = None,
    new_function: str | None = None,
) -> Decision:
    """Amend a Bot/Worker (or Agent) template. Returns a new revision and the one to archive."""
    if template.tier not in (4, 5):
        return Decision(False, "only-agent-and-bot-templates-are-modifiable")
    if new_function is not None and new_function != template.function:
        return Decision(False, "function-change-forbidden")
    if grantor.tier != 0 and grantor.function != template.function:
        return Decision(False, "function-mismatch")
    level = template.level if new_level is None else new_level
    ok, why = may_amend(policy, grantor, template.tier, level, tier_change=new_tier is not None and new_tier != template.tier)
    if not ok:
        return Decision(False, why)
    skills = (template.skills - remove_skills) | add_skills
    if len(skills) > MAX_SKILLS:
        return Decision(False, "too-many-skills")
    new = dataclasses.replace(template, level=level, skills=frozenset(skills), revision=template.revision + 1)
    return Decision(True, "ok", template=new, archived=template)


def validate_roster(ai: Entity, agents: list[Template], bots: list[Template]) -> list[str]:
    """Findings for an AI's managed set: at most 1 agent, 3 bot types, all of the AI's function."""
    out: list[str] = []
    if ai.tier != 3:
        out.append("roster-owner-must-be-tier-3-ai")
    if len(agents) > MAX_AGENTS_PER_AI:
        out.append(f"too-many-agents:{len(agents)}>{MAX_AGENTS_PER_AI}")
    if len(bots) > MAX_BOT_TYPES_PER_AI:
        out.append(f"too-many-bot-types:{len(bots)}>{MAX_BOT_TYPES_PER_AI}")
    out += [f"wrong-tier:{t.id}" for t in agents if t.tier != 4]
    out += [f"wrong-tier:{t.id}" for t in bots if t.tier != 5]
    out += [f"function-mismatch:{t.id}" for t in (*agents, *bots) if t.function != ai.function]
    return out
