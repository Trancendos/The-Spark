import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import route_plan as rp  # noqa: E402

ROUTES = rp.load_json("config/filing-routes.json")["routes"]


def plan(*items):
    return {p["path"]: p for p in rp.build_plan(list(items), ROUTES)}


def test_each_class_goes_where_the_owner_said():
    out = plan({"path": "a.md", "class": "documentation", "location": "PID-CRX"},
               {"path": "b", "class": "general_unorganised"}, {"path": "c.tgz", "class": "archive_to_unpack"},
               {"path": "d.py", "class": "artifact"},
               {"path": "p", "class": "project_pack", "project_id": "P1", "signoff": True})
    assert [out[k]["destination"] for k in ("a.md", "b", "c.tgz", "d.py", "p")] == ["PID-CRX", "PID-DOC", "PID-DOC", "PID-ART", "PID-WRK"]


def test_nothing_is_guessed_and_unsigned_projects_are_held():
    out = plan({"path": "x"}, {"path": "y", "class": "documentation"}, {"path": "z", "class": "documentation", "location": "bad"},
               {"path": "p", "class": "project_pack", "project_id": "P1"}, {"path": "q", "class": "project_pack", "signoff": True})
    assert [out[k]["status"] for k in ("x", "y", "z", "p", "q")] == ["unrouted", "unrouted", "unrouted", "held", "unrouted"]
    assert all(v["destination"] is None for v in out.values())


def test_cli_exit_codes_and_no_output_on_bad_input(tmp_path):
    f = tmp_path / "i.json"
    f.write_text(json.dumps([{"path": "a", "class": "artifact"}]))
    assert rp.main(["--items", str(f), "--out", str(tmp_path / "p.json")]) == 0
    f.write_text(json.dumps([{"path": "a"}]))
    assert rp.main(["--items", str(f)]) == 1
    f.write_text(json.dumps([{"nope": 1}]))
    out = tmp_path / "bad.json"
    assert rp.main(["--items", str(f), "--out", str(out)]) == 2 and not out.exists()
