import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import entity_resolve as er  # noqa: E402

FW = er.load_json("config/entity-frameworks.json")
RULES = er.load_json("config/entity-discovery-rules.json")
REG = {"entities": [{"id": "PID-CRX", "type": "location", "name": "The Cryptex", "pillar": "Security"}]}


def run(obs, filled=None):
    return {e["id"]: e for e in er.resolve(obs, FW, RULES, REG, filled or {})}


def test_unknown_things_stay_unclassified_not_guessed():
    out = run([{"id": "o1", "name": "mystery-box", "host": "10.0.0.9", "port": 9000}])
    assert out["o1"]["status"] == "unclassified" and out["o1"]["kind"] is None


def test_explicit_label_beats_rules_and_pid_label_makes_a_location():
    out = run([{"id": "o1", "name": "x-bot", "labels": {"kind": "agent"}},
               {"id": "o2", "name": "api", "labels": {"pid": "PID-CRX"}}])
    assert out["o1"]["kind"] == "agent" and out["o1"]["how"] == "explicit"
    assert out["o2"]["kind"] == "location" and out["o2"]["how"] == "rule"


def test_app_inside_a_known_location_becomes_a_sub_location():
    out = run([{"id": "o1", "name": "scanner-ui", "parent": "PID-CRX"}])
    assert out["o1"]["kind"] == "sub_location" and "parent_missing" not in out["o1"]["issues"]


def test_sections_fill_top_down_from_ecosystem_and_location():
    filled = {"ecosystem": ["ECO-MODES", "ECO-COST"], "PID-CRX": ["LDS-09"]}
    out = run([{"id": "o1", "name": "scanner-ui", "parent": "PID-CRX", "labels": {"sections": ["SUB-IDENT"]}}], filled)
    s = out["o1"]["sections"]
    assert s["filled"] == ["SUB-IDENT"] and s["inherited"]["SUB-DEPS"] == "PID-CRX:LDS-09"
    assert "SUB-DEPS" not in s["missing"] and "SUB-PURPOSE" in s["missing"]


def test_missing_parent_is_flagged_and_bot_cannot_manage_an_ai():
    out = run([{"id": "a", "name": "n", "labels": {"kind": "ai"}, "parent": "gone"},
               {"id": "b", "name": "w-bot", "labels": {"kind": "bot"}},
               {"id": "c", "name": "x", "labels": {"kind": "ai"}, "parent": "b"}])
    assert "parent_missing" in out["a"]["issues"] and "parent_missing" in out["b"]["issues"]
    assert "tier_violation" in out["c"]["issues"]


def test_ai_roster_limit_is_one_agent_and_three_bots():
    obs = [{"id": "ai1", "name": "a", "labels": {"kind": "ai"}, "parent": "p1"},
           {"id": "p1", "name": "p", "labels": {"kind": "prime"}, "parent": "o1"},
           {"id": "o1", "name": "o", "labels": {"kind": "orchestrator"}, "parent": "none"}]
    obs += [{"id": "g%d" % i, "name": "g", "labels": {"kind": "agent"}, "parent": "ai1"} for i in range(2)]
    assert "ai_roster_exceeded" in run(obs)["ai1"]["issues"]


def test_cli_exit_codes_and_atomic_output(tmp_path, capsys):
    good = tmp_path / "o.json"
    good.write_text(json.dumps([{"id": "o1", "name": "mystery"}]))
    out = tmp_path / "r.json"
    assert er.main(["--observations", str(good), "--json", str(out)]) == 0
    assert json.load(open(out))["summary"]["unclassified"] == 1
    bad = tmp_path / "b.json"
    bad.write_text("{}")
    assert er.main(["--observations", str(bad)]) == 2
    dup = tmp_path / "d.json"
    dup.write_text(json.dumps([{"id": "x"}, {"id": "x"}]))
    assert er.main(["--observations", str(dup)]) == 2
    err = tmp_path / "e.json"
    err.write_text(json.dumps([{"id": "o", "name": "n", "labels": {"kind": "ai"}, "parent": "zz"}]))
    assert er.main(["--observations", str(err)]) == 1


def test_child_before_parent_gets_the_same_kind_as_parent_before_child():
    parent = {"id": "p", "name": "app", "labels": {"pid": "PID-CRX"}}
    child = {"id": "c", "name": "ui", "parent": "p"}
    a = run([dict(child), dict(parent)])
    b = run([dict(parent), dict(child)])
    assert a["c"]["kind"] == b["c"]["kind"] == "sub_location"


def test_pillar_prefix_does_not_excuse_a_missing_parent_outside_the_registry():
    out = run([{"id": "a1", "name": "ai", "labels": {"kind": "ai"}, "parent": "pillar:absent"}])
    assert "parent_missing" in out["a1"]["issues"]
    assert "parent_missing" not in run([])["PID-CRX"]["issues"]


def test_sections_inherit_through_the_effective_state_of_the_parent():
    filled = {"ecosystem": ["ECO-LEGAL"]}
    obs = [{"id": "loc", "name": "x", "labels": {"pid": "PID-CRX", "sections": ["LDS-09"]}},
           {"id": "sub", "name": "ui", "parent": "loc"}]
    s = run(obs, filled)["sub"]["sections"]
    assert s["inherited"].get("SUB-DEPS") == "loc:LDS-09"  # labelled on the parent, not only in `filled`
    assert "SUB-SEC" in s["inherited"]  # LDS-10 is itself inherited by the parent from the ecosystem


def test_bad_field_types_exit_2_not_a_traceback(tmp_path):
    for bad in ([{"id": "x", "labels": ["bot"]}], [{"id": 5}]):
        f = tmp_path / "o.json"
        f.write_text(json.dumps(bad))
        assert er.main(["--observations", str(f)]) == 2
