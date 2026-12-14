import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import scan_ledger as sl  # noqa: E402


def cov(seen, not_seen=(), expected_not_seen=(), complete=True):
    return {"scanned_at": "t", "targets_seen": list(seen), "targets_not_seen": list(not_seen), "expected_not_seen": list(expected_not_seen),
            "complete": complete, "reconciled": True, "probes_planned": 3, "probes_done": 3}


def test_score_counts_misses_false_alive_and_leaves_unverified_unjudged():
    s = sl.score(["a", "ghost", "extra"], {"exists": ["a", "b"], "absent": ["ghost"]})
    assert s["recall"] == 0.5 and s["missed"] == ["b"] and s["false_alive"] == ["ghost"] and s["seen_unverified"] == ["extra"]
    assert sl.score([], {})["recall"] is None


def test_record_is_append_only_and_idempotent(tmp_path):
    led = str(tmp_path / "l.jsonl")
    run = sl.make_run(cov(["a"]), None, None)
    assert sl.append_run(led, run) and not sl.append_run(led, run)
    assert len(sl.read_ledger(led)[0]) == 1
    sl.append_run(led, sl.make_run(cov(["a", "b"]), None, None))
    assert len(open(led).read().splitlines()) == 2


def test_flapping_target_is_at_risk_and_new_target_is_not_rated(tmp_path):
    runs = [sl.make_run(cov(s, ns), None, None) for s, ns in ((["a", "f"], []), (["a"], ["f"]), (["a", "f"], []), (["a"], ["f"]))]
    rep = sl.report(runs, 10)
    assert rep["targets"]["a"]["status"] == "stable" and rep["targets"]["f"]["status"] == "at risk" and rep["at_risk"] == ["f"]
    assert sl.report(runs[:2], 10)["targets"]["f"]["status"].startswith("insufficient")


def test_damaged_ledger_lines_are_counted_not_hidden(tmp_path):
    led = tmp_path / "l.jsonl"
    led.write_text('{"run_id": "x", "seen": [], "not_seen": [], "expected_not_seen": [], "complete": true}\nnot json\n{"run_id": "y", "seen": []}\n')
    runs, bad = sl.read_ledger(str(led))
    assert len(runs) == 1 and bad == 2
    assert sl.main(["report", "--ledger", str(led)]) == 1


def test_cli_record_with_truth_and_bad_inputs(tmp_path, capsys):
    c = tmp_path / "c.json"
    c.write_text(json.dumps(cov(["a"], ["b"])))
    t = tmp_path / "t.json"
    t.write_text(json.dumps({"exists": ["a", "b"], "absent": []}))
    led = str(tmp_path / "l.jsonl")
    assert sl.main(["record", "--coverage", str(c), "--truth", str(t), "--ledger", led]) == 0
    assert json.loads(capsys.readouterr().out)["score"]["recall"] == 0.5
    t.write_text(json.dumps({"exists": "a"}))
    assert sl.main(["record", "--coverage", str(c), "--truth", str(t), "--ledger", led]) == 2
    assert sl.main(["report", "--window", "0", "--ledger", led]) == 2


def test_lessons_register_guards_really_exist():
    lessons = sl.load_json("config/scan-lessons.json")["lessons"]
    assert sl.check_lessons(lessons) == []
    assert sl.check_lessons([{"id": "L", "status": "guarded", "guard": "no/such/file.py"}])
    assert any(les["status"] == "open" for les in lessons)  # known unguarded gaps are kept visible
