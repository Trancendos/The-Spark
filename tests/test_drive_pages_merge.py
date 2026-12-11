import json
import tools.drive_pages_merge as dm


def _page(p, ids):
    p.write_text(json.dumps({"files": [{"id": i} for i in ids]}), encoding="utf-8")


def test_dedupes_across_pages(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    _page(a, ["1", "2"])
    _page(b, ["2", "3"])
    out = tmp_path / "o.json"
    assert dm.main(["--out", str(out), str(a), str(b)]) == 0
    assert [f["id"] for f in json.loads(out.read_text(encoding="utf-8"))] == ["1", "2", "3"]


def test_bad_inputs_exit_2_and_write_nothing(tmp_path):
    out = tmp_path / "o.json"
    assert dm.main(["--out", str(out), str(tmp_path / "missing.json")]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{x", encoding="utf-8")
    assert dm.main(["--out", str(out), str(bad)]) == 2
    noid = tmp_path / "n.json"
    noid.write_text(json.dumps({"files": [{"title": "t"}]}), encoding="utf-8")
    assert dm.main(["--out", str(out), str(noid)]) == 2
    assert not out.exists()
