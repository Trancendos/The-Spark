import json
import tools.location_docs as ld

STD = {"meta": {"placeholder": "TO CONFIRM"}, "sections": [
    {"id": "LDS-01", "title": "Identity", "needs": "n"}, {"id": "LDS-03", "title": "Scope", "needs": "scope needs"},
    {"id": "LDS-07", "title": "Interfaces", "needs": "x"}, {"id": "LDS-08", "title": "Data", "needs": "x"},
    {"id": "LDS-09", "title": "Dep", "needs": "x"}, {"id": "LDS-10", "title": "Sec", "needs": "x"},
    {"id": "LDS-13", "title": "UX", "needs": "x"}, {"id": "LDS-14", "title": "Road", "needs": "x"},
    {"id": "LDS-02", "title": "P", "needs": "x"}, {"id": "LDS-04", "title": "A", "needs": "x"},
    {"id": "LDS-05", "title": "M", "needs": "x"}, {"id": "LDS-06", "title": "R", "needs": "x"},
    {"id": "LDS-11", "title": "E", "needs": "x"}, {"id": "LDS-12", "title": "S", "needs": "x"}]}
LOC = {"Location / Environment": "Turing's Hub", "Pillar / Category": "DevOps", "Lead AI (Tier 3)": "Sam",
       "Primes (Tier 2)": "Trancendos", "Primary Function": "Routes models", "Key Power-Ups (Abilities)": "routing"}
EV = {"name": "Turing's Hub", "pid": "PID-THB", "kind": "code", "code_loc": 1384, "own_tests": 0,
      "dockerfile": False, "compose": [], "compose_other": [], "paths": ["src/personality"]}


def test_slug_and_render_marks_unknowns():
    assert ld.slug("Turing's Hub") == "turings-hub"
    text = ld.render(LOC, EV, STD)
    r = ld.audit_doc(text, STD)
    assert r["LDS-02"] == "complete" and r["LDS-03"] == "placeholder"
    assert r["LDS-11"] == "complete" and "NOT evidenced" in text
    assert r["LDS-06"] == "placeholder"  # bots missing in LOC -> TO CONFIRM, never invented


def test_generate_never_overwrites(tmp_path):
    p = tmp_path / "a.md"
    assert ld.write_new(str(p), "one") is True
    assert ld.write_new(str(p), "two") is False
    assert p.read_text(encoding="utf-8") == "one"


def test_overlap_flags_same_lead_and_wording():
    a = dict(LOC, **{"Location / Environment": "A", "Primary Function": "cron scheduling timers workflows"})
    b = dict(LOC, **{"Location / Environment": "B", "Primary Function": "cron scheduling timers workflows"})
    c = dict(LOC, **{"Location / Environment": "C", "Lead AI (Tier 3)": "Zed", "Primary Function": "audio mixing"})
    found = ld.overlaps([a, b, c], [], 0.30)
    assert [(x, y) for x, y, _, _ in found] == [("A", "B")]
    assert any("same Lead AI" in r for r in found[0][2])


def test_cli_exit_codes(tmp_path):
    for n, v in (("m", {"locations": [LOC]}), ("e", [EV]), ("s", STD)):
        (tmp_path / (n + ".json")).write_text(json.dumps(v), encoding="utf-8")
    base = ["--master", str(tmp_path / "m.json"), "--evidence", str(tmp_path / "e.json"),
            "--standard", str(tmp_path / "s.json"), "--docs", str(tmp_path / "d")]
    assert ld.main(["audit"] + base) == 1          # no profile yet -> gaps
    assert ld.main(["generate"] + base) == 0
    assert ld.main(["audit"] + base) == 1          # placeholders remain -> gaps
    assert ld.main(["audit", "--master", str(tmp_path / "none.json")]) == 2


def _rules_file(tmp_path):
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"rules": [{"id": "PR-9", "pid": "PID-THB", "pattern": "x", "why": "Routing belongs here."}]}),
                 encoding="utf-8")
    return p


def test_boundary_block_marked_unconfirmed_and_lists_neighbours():
    other = dict(LOC, **{"Location / Environment": "Citadel", "Primary Function": "Deploys things"})
    txt = ld.boundary_block(LOC, [LOC, other], _rules_for(), {ld.norm("Turing's Hub"): "PID-THB"})
    assert "UNCONFIRMED" in txt and "Citadel: Deploys things" in txt and "PR-9" in txt
    assert "also leads: Citadel" in txt  # same Lead AI "Sam"


def _rules_for():
    return [{"id": "PR-9", "pid": "PID-THB", "why": "Routing belongs here."}]


def test_unconfirmed_counts_as_incomplete_and_apply_is_idempotent(tmp_path):
    for n, v in (("m", {"locations": [LOC]}), ("e", [EV]), ("s", STD)):
        (tmp_path / (n + ".json")).write_text(json.dumps(v), encoding="utf-8")
    base = ["--master", str(tmp_path / "m.json"), "--evidence", str(tmp_path / "e.json"),
            "--standard", str(tmp_path / "s.json"), "--docs", str(tmp_path / "d"),
            "--rules", str(_rules_file(tmp_path)), "--archive", str(tmp_path / "arch" / "a.md"),
            "--report", str(tmp_path / "rep.md")]
    assert ld.main(["generate"] + base) == 0
    assert ld.main(["boundaries"] + base) == 0
    doc = (tmp_path / "d" / "turings-hub.md").read_text(encoding="utf-8")
    assert "UNCONFIRMED" in doc
    assert ld.audit_doc(doc, STD)["LDS-03"] == "placeholder"      # a draft is not "complete"
    assert "LDS-03 (replaced)" in (tmp_path / "arch" / "a.md").read_text(encoding="utf-8")  # replaced text archived
    first = (tmp_path / "d" / "turings-hub.md").read_text(encoding="utf-8")
    assert ld.main(["boundaries"] + base) == 0
    assert (tmp_path / "d" / "turings-hub.md").read_text(encoding="utf-8") == first   # not re-applied


def test_confirmed_section_is_never_overwritten(tmp_path):
    for n, v in (("m", {"locations": [LOC]}), ("e", [EV]), ("s", STD)):
        (tmp_path / (n + ".json")).write_text(json.dumps(v), encoding="utf-8")
    base = ["--master", str(tmp_path / "m.json"), "--evidence", str(tmp_path / "e.json"),
            "--standard", str(tmp_path / "s.json"), "--docs", str(tmp_path / "d"),
            "--rules", str(_rules_file(tmp_path)), "--archive", str(tmp_path / "a.md"), "--report", str(tmp_path / "r.md")]
    assert ld.main(["generate"] + base) == 0
    p = tmp_path / "d" / "turings-hub.md"
    ld.replace_section(str(p), "LDS-03", "Owner-written boundary text.")
    assert ld.main(["boundaries"] + base) == 0
    assert "Owner-written boundary text." in p.read_text(encoding="utf-8")
    assert "UNCONFIRMED" not in ld.sections_of(p.read_text(encoding="utf-8"))["LDS-03"]


def test_unreadable_profile_exits_2_not_a_traceback(tmp_path):
    for n, v in (("m", {"locations": [LOC]}), ("e", [EV]), ("s", STD)):
        (tmp_path / (n + ".json")).write_text(json.dumps(v), encoding="utf-8")
    (tmp_path / "d" / "turings-hub.md").mkdir(parents=True)   # a directory where the profile file should be
    base = ["--master", str(tmp_path / "m.json"), "--evidence", str(tmp_path / "e.json"),
            "--standard", str(tmp_path / "s.json"), "--docs", str(tmp_path / "d"),
            "--rules", str(_rules_file(tmp_path)), "--archive", str(tmp_path / "a.md"), "--report", str(tmp_path / "r.md")]
    assert ld.main(["boundaries"] + base) == 2
    assert ld.main(["audit"] + base) == 2
    assert not (tmp_path / "r.md").exists()
