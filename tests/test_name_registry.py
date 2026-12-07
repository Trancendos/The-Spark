import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import name_registry as nr  # noqa: E402

TABLE = """# x
## Full Entity Table
| PID | Name | Pillar | Lead | Primes | Agent1 | Agent2 | B1 | B2 | B3 | B4 |
|---|---|---|---|---|---|---|---|---|---|---|
| PID-AAA | Alpha | Sec | Ann (AID-AAA-01) | The Guardian | Ag1 (SID-AAA-01) | Ag2 (SID-AAA-02) | B1 (NID-AAA-01) | B2 (NID-AAA-02) | B3 (NID-AAA-03) | B4 (NID-AAA-04) |
| PID-BBB | Beta | Fin | Bob (AID-BBB-01) | Dorris Fontaine | Ag3 (SID-BBB-01) | Ag4 (SID-BBB-02) | B5 (NID-BBB-01) | B6 (NID-BBB-02) | B7 (NID-BBB-03) | B8 (NID-BBB-04) |

---
"""


def test_parse_and_validate_clean():
    locs = nr.parse_entity_table(TABLE)
    assert [l["pid"] for l in locs] == ["PID-AAA", "PID-BBB"]
    assert sum(len(l["entities"]) for l in locs) == 14
    assert nr.validate(locs) == []


def test_validate_flags_duplicate_and_wrong_code():
    bad = TABLE.replace("B8 (NID-BBB-04)", "B8 (NID-AAA-01)")
    probs = nr.validate(nr.parse_entity_table(bad))
    assert any("duplicate ID NID-AAA-01" in p for p in probs)
    assert any("sits under PID-BBB but carries code AAA" in p for p in probs)


def test_missing_id_is_a_problem_not_a_crash():
    bad = TABLE.replace("B3 (NID-AAA-03)", "B3")
    assert any("no valid ID" in p for p in nr.validate(nr.parse_entity_table(bad)))


def test_missing_table_raises():
    try:
        nr.parse_entity_table("# nothing")
    except nr.RegistryError:
        return
    raise AssertionError("expected RegistryError")


def test_duplicate_names_across_locations():
    dup = TABLE.replace("B5 (NID-BBB-01)", "B1 (NID-BBB-01)")
    assert nr.duplicate_names(nr.parse_entity_table(dup))


def test_inventory_reconcile():
    locs = nr.parse_entity_table(TABLE)
    inv = "ServiceID,ServiceName,PID,Tier3AI,Owner\nS1,a,PID-AAA,Ann,x\nS2,b,,Unmapped,x\nS3,c,PID-ZZZ,Ann,x\nS4,d,PID-BBB,Zed,x\n"
    r = nr.reconcile_inventory(locs, inv)
    assert r["no_pid"] == ["S2"] and r["unknown_pid"] == [("S3", "PID-ZZZ")]
    assert [x[0] for x in r["lead_mismatch"]] == ["S4"]


def test_inventory_without_pid_column_is_error():
    try:
        nr.reconcile_inventory(nr.parse_entity_table(TABLE), "ServiceID\nS1\n")
    except nr.RegistryError:
        return
    raise AssertionError("expected RegistryError")


def test_audit_counts_variants_and_history(tmp_path):
    (tmp_path / "a.md").write_text("Dorris Fontayne and Dorris Fontayne", encoding="utf-8")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "h.md").write_text("Dorris Fontayne", encoding="utf-8")
    aliases = nr.load_aliases(str(os.path.join(os.path.dirname(__file__), "..", "config", "name-aliases.json")))
    hits = nr.audit(str(tmp_path), aliases, allow=("logs",))
    h = next(x for x in hits if x["variant"] == "Dorris Fontayne")
    assert h["count"] == 2 and h["allowed"] == 1


def test_audit_missing_dir_and_bad_aliases(tmp_path):
    try:
        nr.audit(str(tmp_path / "nope"), [])
    except nr.RegistryError:
        pass
    else:
        raise AssertionError
    p = tmp_path / "al.json"
    p.write_text(json.dumps({"aliases": [{"canonical": "A", "variants": ["A"]}]}), encoding="utf-8")
    try:
        nr.load_aliases(str(p))
    except nr.RegistryError:
        return
    raise AssertionError


def test_cli_build_exit_codes(tmp_path, capsys):
    e = tmp_path / "e.md"
    e.write_text(TABLE, encoding="utf-8")
    assert nr.main(["build", "--entities", str(e)]) == 0
    assert nr.main(["build", "--entities", str(tmp_path / "missing.md")]) == 2


def test_lead_cell_must_hold_an_AID():
    bad = TABLE.replace("Ann (AID-AAA-01)", "Ann (SID-AAA-09)")
    assert any("expects AID" in p for p in nr.validate(nr.parse_entity_table(bad)))


def test_short_location_row_is_reported_not_dropped():
    short = TABLE.replace(" B8 (NID-BBB-04) |", "")
    probs = nr.validate(nr.parse_entity_table(short))
    assert any("PID-BBB" in p and "cells" in p for p in probs)


def test_overlapping_lead_names_are_not_the_same_identity():
    locs = nr.parse_entity_table(TABLE)
    inv = "ServiceID,ServiceName,PID,Tier3AI,Owner\nS1,a,PID-AAA,Annette,x\n"
    assert [x[0] for x in nr.reconcile_inventory(locs, inv)["lead_mismatch"]] == ["S1"]


def test_audit_skips_the_aliases_file_and_reports_unreadable_content(tmp_path):
    al = tmp_path / "al.json"
    al.write_text(json.dumps({"aliases": [{"canonical": "Ann", "variants": ["Anne"]}]}), encoding="utf-8")
    aliases = nr.load_aliases(str(al))
    problems = []
    assert nr.audit(str(tmp_path), aliases, skip=(str(al),), problems=problems) == [] and problems == []
    (tmp_path / "x.md").write_bytes(b"Anne")
    os.chmod(tmp_path / "x.md", 0)
    if os.geteuid() != 0:
        nr.audit(str(tmp_path), aliases, skip=(str(al),), problems=problems)
        assert problems


def test_build_without_md_prints_the_reconciliation(tmp_path, capsys):
    e = tmp_path / "e.md"
    e.write_text(TABLE, encoding="utf-8")
    inv = tmp_path / "i.csv"
    inv.write_text("ServiceID,ServiceName,PID,Tier3AI,Owner\nS1,a,PID-ZZZ,Ann,x\n", encoding="utf-8")
    nr.main(["build", "--entities", str(e), "--inventory", str(inv)])
    assert "PID-ZZZ" in capsys.readouterr().out


def test_unlistable_directory_is_reported_as_a_problem(tmp_path, monkeypatch):
    def failing_walk(root, onerror=None, **kw):
        onerror(PermissionError("denied"))
        return iter(())

    monkeypatch.setattr(nr.os, "walk", failing_walk)
    problems = []
    assert nr.audit(str(tmp_path), [], problems=problems) == []
    assert problems and "cannot list a directory" in problems[0]


def test_audit_cli_exits_2_when_the_scan_was_incomplete(tmp_path, monkeypatch, capsys):
    al = tmp_path / "al.json"
    al.write_text(json.dumps({"aliases": [{"canonical": "Ann", "variants": ["Anne"]}]}), encoding="utf-8")

    def failing_walk(root, onerror=None, **kw):
        onerror(PermissionError("denied"))
        return iter(())

    monkeypatch.setattr(nr.os, "walk", failing_walk)
    assert nr.main(["audit", "--aliases", str(al), "--root", str(tmp_path), "--strict"]) == 2
    assert "incomplete" in capsys.readouterr().err
