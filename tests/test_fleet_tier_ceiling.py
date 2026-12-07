import pytest

from spark.fleet.tier_ceiling import (
    Entity, PolicyError, Template, check_entity, may_amend, modify_template, parse_policy, validate_roster,
)

P = parse_policy()
PRIME = Entity("prime", 2, 80, "security")
AI = Entity("ai", 3, 60, "security")
BOT_T = Template("bot-1", 5, "security", 10, frozenset({"scan"}))
AGENT_T = Template("agent-1", 4, "security", 30)


def test_default_markers_strictly_decrease():
    assert [P.markers[t] for t in (1, 2, 3, 4, 5)] == [100, 80, 60, 40, 20]


@pytest.mark.parametrize("raw", [{}, {"markers": {"1": 10, "2": 10, "3": 5, "4": 4, "5": 3}}, {"markers": {"1": 9, "2": 8}}, {"markers": {"1": 9, "2": 8, "3": 7, "4": 6, "5": -1}}])
def test_bad_policy_rejected(raw):
    with pytest.raises(PolicyError):
        parse_policy(raw)


def test_bot_can_be_raised_to_agent_marker_not_past_it():
    d = modify_template(P, AI, BOT_T, new_level=20)
    assert d.allowed and d.template.level == 20 and d.template.revision == 2 and d.archived is BOT_T
    d = modify_template(P, AI, BOT_T, new_level=21)
    assert not d.allowed and d.reason == "above-bot-marker"


def test_agent_never_passes_ai_marker_and_never_the_grantor():
    assert not modify_template(P, AI, AGENT_T, new_level=41).allowed
    low_ai = Entity("ai2", 3, 25, "security")
    assert modify_template(P, low_ai, AGENT_T, new_level=26).reason == "above-grantor-level"


def test_amendment_cannot_promote_a_bot_to_an_agent():
    d = modify_template(P, PRIME, BOT_T, new_tier=4)
    assert not d.allowed and d.reason == "tier-change-forbidden"


def test_lower_tier_cannot_amend_higher_or_equal():
    agent = Entity("a", 4, 40, "security")
    assert may_amend(P, agent, 3, 10) == (False, "grantor-must-outrank-target")
    assert may_amend(P, AI, 3, 10) == (False, "grantor-must-outrank-target")
    assert may_amend(P, AI, 5, 10) == (True, "ok")


def test_function_must_match_and_cannot_change():
    other = Entity("fin", 3, 60, "finance")
    assert modify_template(P, other, BOT_T, new_level=11).reason == "function-mismatch"
    assert modify_template(P, AI, BOT_T, new_function="finance").reason == "function-change-forbidden"


def test_skills_can_be_added_and_removed_and_original_is_kept_for_archive():
    d = modify_template(P, AI, BOT_T, add_skills=frozenset({"report"}), remove_skills=frozenset({"scan"}))
    assert d.template.skills == frozenset({"report"})
    assert d.archived.skills == frozenset({"scan"})  # previous revision untouched


def test_only_agent_and_bot_templates_are_modifiable():
    t = Template("ai-t", 3, "security", 10)
    assert modify_template(P, PRIME, t).reason == "only-agent-and-bot-templates-are-modifiable"


def test_entity_over_its_own_marker_is_flagged():
    assert check_entity(P, Entity("b", 5, 21, "x")) == (False, "level-above-bot-marker")
    assert check_entity(P, Entity("h", 0, 10_000, "x")) == (True, "ok")  # humans are not capped
    assert not check_entity(P, Entity("b", 9, 1, "x"))[0]


def test_invalid_grantor_is_refused():
    bad = Entity("p", 2, 999, "security")
    ok, why = may_amend(P, bad, 5, 5)
    assert not ok and why.startswith("grantor-invalid")


def test_bool_and_negative_levels_refused():
    assert may_amend(P, AI, 5, True)[1] == "invalid-level"
    assert may_amend(P, AI, 5, -1)[1] == "invalid-level"


def test_roster_rules():
    assert validate_roster(AI, [AGENT_T], [BOT_T]) == []
    many = validate_roster(AI, [AGENT_T, AGENT_T], [BOT_T] * 4)
    assert "too-many-agents:2>1" in many and "too-many-bot-types:4>3" in many
    assert "function-mismatch:bot-1" in validate_roster(AI, [], [Template("bot-1", 5, "finance", 5)])
    assert "roster-owner-must-be-tier-3-ai" in validate_roster(PRIME, [], [])
    assert "wrong-tier:agent-1" in validate_roster(AI, [Template("agent-1", 5, "security", 5)], [])
