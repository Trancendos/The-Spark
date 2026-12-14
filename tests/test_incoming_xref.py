import json

import pytest

import tools.incoming_xref as xr

CATALOGUE = "| 1 | **The Spark** | PID-SPK |\n| 2 | **The Library** | PID-LIB |\n"
RULES = [
    {"id": "R1", "class": "SENSITIVE", "pid": None, "pattern": "recovery.?codes", "why": "x"},
    {"id": "R2", "class": "OWN", "pid": "PID-SPK", "pattern": "the-spark", "why": "x"},
    {"id": "R3", "class": "REFERENCE", "pid": "PID-LIB", "pattern": "docusaurus", "why": "x"},
]


def _compiled():
    return xr.compile_rules(RULES, {"PID-SPK", "PID-LIB"})


def test_first_matching_rule_wins_and_unmatched_is_kept():
    items = [{"title": "hostinger-recovery-codes.txt"}, {"title": "The-Spark-main.zip"},
             {"title": "docusaurus-main.zip"}, {"title": "mystery.bin"}]
    groups = xr.build_plan(items, _compiled())
    assert [i["title"] for i in groups[("SENSITIVE", None)]] == ["hostinger-recovery-codes.txt"]
    assert groups[("OWN", "PID-SPK")][0]["title"] == "The-Spark-main.zip"
    assert groups[("UNMATCHED", None)][0]["title"] == "mystery.bin"


def test_unknown_pid_in_a_rule_is_rejected():
    bad = [{"id": "R9", "class": "OWN", "pid": "PID-ZZZ", "pattern": "x", "why": "x"}]
    with pytest.raises(ValueError):
        xr.compile_rules(bad, {"PID-SPK"})


def test_cli_writes_plan_and_never_reads_contents(tmp_path):
    inv = tmp_path / "inv.json"
    inv.write_text(json.dumps([{"title": "The-Spark-main.zip"}, {"title": "other.zip"}]), encoding="utf-8")
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"rules": RULES}), encoding="utf-8")
    cat = tmp_path / "cat.md"
    cat.write_text(CATALOGUE, encoding="utf-8")
    out = tmp_path / "plan.md"
    assert xr.main(["--inventory", str(inv), "--rules", str(rules), "--catalogue", str(cat), "--md", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "The Spark (PID-SPK): 1" in text and "UNMATCHED" in text


def test_cli_exits_2_on_missing_input_and_writes_nothing(tmp_path):
    out = tmp_path / "plan.md"
    code = xr.main(["--inventory", str(tmp_path / "nope.json"), "--rules", str(tmp_path / "r.json"),
                    "--catalogue", str(tmp_path / "c.md"), "--md", str(out)])
    assert code == 2 and not out.exists()


def test_shipped_rules_only_use_catalogue_pids():
    names = xr.catalogue_names("docs/architecture/LOCATION-CATALOGUE.md")
    xr.compile_rules(xr.load_json("config/incoming-xref-rules.json")["rules"], set(names))


def test_render_handles_classes_with_and_without_a_location():
    items = [{"title": "a-recovery-codes.txt"}, {"title": "the-spark.zip"}, {"title": "the-spark-2.zip"}]
    rules = RULES + [{"id": "R4", "class": "OWN", "pid": None, "pattern": "the-spark-2", "why": "x"}]
    groups = xr.build_plan(items, xr.compile_rules(rules, {"PID-SPK", "PID-LIB"}))
    text = xr.render(groups, {"PID-SPK": "The Spark"}, 3)
    assert text.index("The Spark (PID-SPK)") < text.index("no Location")


def test_cad_token_does_not_match_academy_and_bad_class_is_rejected():
    import pytest
    import tools.incoming_xref as x
    import json
    rules = json.load(open("config/incoming-xref-rules.json", encoding="utf-8"))
    rules = rules["rules"] if isinstance(rules, dict) else rules
    known = {r["pid"] for r in rules if r.get("pid")}
    compiled = x.compile_rules(rules, known)
    assert x.classify("academy.zip", compiled)["pid"] != "PID-VR3"
    assert x.classify("part_cad_model.zip", compiled)["pid"] == "PID-VR3"
    with pytest.raises(ValueError):
        x.compile_rules([{"id": "X", "class": "own", "pid": None, "pattern": "a"}], set())


def test_render_keeps_each_title_on_one_literal_line():
    import tools.incoming_xref as x
    groups = {("OWN", None): [{"title": "notes\n\n## OWN"}]}
    text = x.render(groups, {}, 1)
    assert "\n## OWN" not in text.split("### no Location")[1]
