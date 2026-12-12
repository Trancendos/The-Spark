import csv
import json
import tools.drive_location_matrix as m

ROOT = "R"


def _items():
    f = "application/vnd.google-apps.folder"
    return [
        {"id": "P", "title": "Pillars", "mimeType": f, "parentId": ROOT},
        {"id": "K", "title": "Knowledge", "mimeType": f, "parentId": "P"},
        {"id": "L", "title": "The Studio", "mimeType": f, "parentId": "K"},
        {"id": "d1", "title": "a.md", "mimeType": "text/markdown", "parentId": "L"},
        {"id": "d2", "title": "b.py", "mimeType": "text/x-python", "parentId": "L"},
    ]


def test_exact_match_not_substring():
    stats = m.drive_stats(_items(), ROOT)
    assert m.match_drive("The Studio", stats) == "The Studio"
    assert m.match_drive("Sashas Photo Studio", stats) is None


def test_matrix_end_to_end(tmp_path):
    files = {
        "pages": _items(),
        "master": [["h"], ["The Studio", "Creativity", "Voxx", "x", "x", "Prime"],
                   ["Sashas Photo Studio", "Creativity", "K", "x", "x", "Voxx"]],
        "evidence": [{"name": "The Studio", "pid": "PID-STD", "kind": "code", "code_loc": 524,
                      "own_tests": 0, "dockerfile": True, "compose": [], "paths": ["w/s"]}],
        "placement": [{"pid": "PID-STD"}],
    }
    args = []
    for k, v in files.items():
        p = tmp_path / (k + ".json")
        p.write_text(json.dumps(v), encoding="utf-8")
        args += ["--" + k, str(p)]
    out = tmp_path / "o.csv"
    assert m.main(args + ["--root", ROOT, "--out", str(out)]) == 0
    rows = list(csv.reader(out.open(encoding="utf-8")))
    assert rows[1][4].startswith("Skeleton") and rows[1][7] == "1" and rows[1][15] == "Yes"
    assert rows[2][4] == "Not found in items read" and rows[2][15] == "No evidence"


def test_bad_input_exit_2_no_output(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{x", encoding="utf-8")
    out = tmp_path / "o.csv"
    rc = m.main(["--pages", str(bad), "--root", "R", "--master", str(bad), "--evidence", str(bad),
                 "--placement", str(bad), "--out", str(out)])
    assert rc == 2 and not out.exists()
    assert m.main(["--pages", str(tmp_path / "none.json"), "--root", "R", "--master", str(bad),
                   "--evidence", str(bad), "--placement", str(bad), "--out", str(out)]) == 2
