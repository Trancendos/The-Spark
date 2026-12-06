import json
import os

import pytest

from tools import placement_map as pm

CATALOGUE = """| # | Location | PID | Pillar | Prime | Lead | Status | Code | What |
|---|---|---|---|---|---|---|---|---|
| 1 | **Lab** | PID-LAB | Dev | X | Dr | ok | `a/` | p |
| 2 | **Finance** | PID-RBA | Fin | X | D | ok | `b/` | p |
| 3 | **Hive** | PID-HVE | Arch | X | Q | ok | `c/` | p |
"""
PIDS = {"PID-LAB", "PID-RBA", "PID-HVE"}


def write(tmp_path, name, text):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


def rules_file(tmp_path, rules):
    return write(tmp_path, "rules.json", json.dumps({"rules": rules}))


R = [
    {"id": "R1", "pid": "PID-HVE", "pattern": "^hive", "why": "swarm"},
    {"id": "R2", "pid": "PID-RBA", "pattern": "stripe|cost", "why": "money"},
    {"id": "R3", "pid": "PID-LAB", "pattern": "^theDr|review", "why": "code health"},
]


def test_catalogue_pids_are_extracted_and_an_empty_catalogue_is_an_error(tmp_path):
    assert pm.catalogue_pids(write(tmp_path, "c.md", CATALOGUE)) == PIDS
    with pytest.raises(pm.PlacementError, match="no Locations"):
        pm.catalogue_pids(write(tmp_path, "e.md", "# nothing"))
    with pytest.raises(pm.PlacementError, match="cannot read catalogue"):
        pm.catalogue_pids(str(tmp_path / "missing.md"))


def test_valid_rules_load_in_order(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    assert [r.id for r in rules] == ["R1", "R2", "R3"]


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda r: r + [dict(r[0])], "duplicate rule id"),
        (lambda r: r + [{"id": "R9", "pid": "PID-NOPE", "pattern": "x", "why": "w"}], "not a Location in the catalogue"),
        (lambda r: r + [{"id": "R9", "pid": "PID-LAB", "pattern": "(", "why": "w"}], "invalid pattern"),
        (lambda r: r + [{"id": "R9", "pid": "PID-LAB", "pattern": "x"}], "needs non-empty string"),
        (lambda r: r + ["not an object"], "needs non-empty string"),
        (lambda r: [], "no rules"),
    ],
)
def test_bad_rules_are_typed_errors(tmp_path, mutate, message):
    with pytest.raises(pm.PlacementError, match=message):
        pm.load_rules(rules_file(tmp_path, mutate(R)), PIDS)


def test_unreadable_or_malformed_rules_file_is_a_typed_error(tmp_path):
    with pytest.raises(pm.PlacementError, match="cannot read rules"):
        pm.load_rules(str(tmp_path / "nope.json"), PIDS)
    with pytest.raises(pm.PlacementError, match="not valid"):
        pm.load_rules(write(tmp_path, "bad.json", "{not json"), PIDS)
    with pytest.raises(pm.PlacementError, match="not valid"):
        pm.load_rules(write(tmp_path, "nokey.json", "{}"), PIDS)


def test_first_matching_rule_wins(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R + [{"id": "R4", "pid": "PID-LAB", "pattern": "hive", "why": "later"}]), PIDS)
    assert pm.match("hiveScanner", rules).id == "R1"      # R4 also matches but comes later
    assert pm.match("costReview", rules).id == "R2"       # R2 before R3
    assert pm.match("somethingElse", rules) is None


def test_tests_travel_with_their_subject_and_are_marked(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    assert pm.match("stripePayment.test", rules).pid == "PID-RBA"
    root = tmp_path / "repo"
    write(root, "stripePayment.ts", "a\nb\n")
    write(root, "stripePayment.test.ts", "t\n")
    items, _ = pm.place(str(root), rules)
    by_path = {i.path: i for i in items}
    assert by_path["stripePayment.test.ts"].is_test and by_path["stripePayment.test.ts"].pid == "PID-RBA"
    assert not by_path["stripePayment.ts"].is_test


def test_unmatched_and_non_code_files_are_handled_without_guessing(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    root = tmp_path / "repo"
    write(root, "mystery.ts", "x\n")
    write(root, "README.md", "doc\n")
    write(root, "hiveScanner.ts", "1\n2\n3\n")
    items, _ = pm.place(str(root), rules)
    assert {i.path for i in items} == {"mystery.ts", "hiveScanner.ts"}   # README is not source
    mystery = next(i for i in items if i.path == "mystery.ts")
    assert mystery.pid is None and mystery.rule is None
    assert next(i for i in items if i.path == "hiveScanner.ts").lines == 3


def test_recursion_is_opt_in_and_skips_vendored_directories(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    root = tmp_path / "repo"
    write(root, "top.ts", "x\n")
    write(root, "sub/hiveInner.ts", "x\n")
    write(root, "node_modules/hiveVendored.ts", "x\n")
    flat, _ = pm.place(str(root), rules)
    deep, _ = pm.place(str(root), rules, recursive=True)
    assert [i.path for i in flat] == ["top.ts"]
    assert sorted(i.path for i in deep) == ["sub/hiveInner.ts", "top.ts"]


def test_missing_checkout_is_a_typed_error(tmp_path):
    with pytest.raises(pm.PlacementError, match="checkout not found"):
        pm.place(str(tmp_path / "nope"), [])


def test_unlistable_directories_are_counted(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    write(root, "a.ts", "x\n")

    def fake_walk(base, onerror=None, **_):
        onerror(PermissionError("denied"))
        yield base, [], []

    monkeypatch.setattr(pm.os, "walk", fake_walk)
    items, unlistable = pm.place(str(root), [], recursive=True)
    assert unlistable == 1 and items == []


def test_unreadable_file_still_gets_a_placement_with_zero_lines(tmp_path, monkeypatch):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    root = tmp_path / "repo"
    write(root, "hiveA.ts", "x\ny\n")
    monkeypatch.setattr(pm, "_read", lambda p: None)
    items, _ = pm.place(str(root), rules)
    assert items[0].pid == "PID-HVE" and items[0].lines == 0


def test_markdown_groups_by_location_with_unmapped_last(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, R), PIDS)
    root = tmp_path / "repo"
    for n in ("hiveA.ts", "hiveB.ts", "costX.ts", "mystery.ts"):
        write(root, n, "x\n")
    items, unlistable = pm.place(str(root), rules)
    md = pm.to_markdown(items, "demo", unlistable)
    rows = [l for l in md.splitlines() if l.startswith("| PID-") or l.startswith("| UNMAPPED")]
    assert [r.split("|")[1].strip() for r in rows] == ["PID-HVE", "PID-RBA", "UNMAPPED"]
    assert "4 source files; 3 matched; 1 unmapped" in md and md.startswith("<!-- GENERATED")


def test_cli_success_writes_outputs_and_failure_returns_2(tmp_path, capsys):
    cat, rules = write(tmp_path, "c.md", CATALOGUE), rules_file(tmp_path, R)
    root = tmp_path / "repo"
    write(root, "hiveA.ts", "x\n")
    out_json, out_md = str(tmp_path / "o.json"), str(tmp_path / "o.md")
    assert pm.main(["--root", str(root), "--rules", rules, "--catalogue", cat, "--json", out_json, "--md", out_md]) == 0
    assert json.load(open(out_json))[0]["pid"] == "PID-HVE" and os.path.exists(out_md)
    capsys.readouterr()
    assert pm.main(["--root", str(root), "--rules", str(tmp_path / "x.json"), "--catalogue", cat]) == 2
    assert "cannot read rules" in capsys.readouterr().err


def test_write_failure_is_a_typed_error(tmp_path):
    with pytest.raises(pm.PlacementError, match="cannot write"):
        pm._write(str(tmp_path / "no-dir" / "x"), "t")


def test_the_shipped_rules_are_valid_against_the_real_catalogue():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pids = pm.catalogue_pids(os.path.join(here, "docs/architecture/LOCATION-CATALOGUE.md"))
    rules = pm.load_rules(os.path.join(here, "config/placement-rules.json"), pids)
    assert len(rules) >= 10 and len({r.id for r in rules}) == len(rules)


def test_test_and_spec_suffixes_are_ignored_for_end_anchored_patterns(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, [{"id": "E1", "pid": "PID-RBA", "pattern": "payment$", "why": "w"}]), PIDS)
    assert pm.match("stripePayment.test", rules).id == "E1"
    assert pm.match("stripePayment.spec", rules).id == "E1"
    assert pm.match("stripePayment.testing", rules) is None   # only a trailing .test / .spec is a test suffix


def test_matching_ignores_case(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, [{"id": "C1", "pid": "PID-RBA", "pattern": "stripe", "why": "w"}]), PIDS)
    assert pm.match("StripeService", rules).id == "C1" and pm.match("STRIPE", rules).id == "C1"


def test_only_a_trailing_test_suffix_is_folded_not_one_in_the_middle(tmp_path):
    rules = pm.load_rules(rules_file(tmp_path, [{"id": "T1", "pid": "PID-RBA", "pattern": r"payment\.helper$", "why": "w"}]), PIDS)
    assert pm.match("stripePayment.test.helper", rules) is None
    assert pm.match("stripePayment.helper", rules).id == "T1"
