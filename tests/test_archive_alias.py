import json
import tools.archive_alias as aa


def _w(p, d):
    p.write_text(json.dumps(d), encoding="utf-8")


def test_moves_not_deletes(tmp_path):
    f = tmp_path / "a.json"
    _w(f, {"aliases": [{"canonical": "X", "variants": ["x"]}, {"canonical": "Y", "variants": []}]})
    assert aa.archive_alias(str(f), "X", "why") == 1
    d = json.loads(f.read_text(encoding="utf-8"))
    assert [a["canonical"] for a in d["aliases"]] == ["Y"]
    assert d["archived_aliases"][0]["canonical"] == "X" and d["archived_aliases"][0]["reason"] == "why"


def test_missing_file_exit_2(tmp_path, capsys):
    assert aa.main(["--file", str(tmp_path / "no.json"), "--canonical", "X", "--reason", "r"]) == 2


def test_bad_shape_and_bad_json_exit_2(tmp_path):
    f = tmp_path / "a.json"
    _w(f, {"nope": 1})
    assert aa.main(["--file", str(f), "--canonical", "X", "--reason", "r"]) == 2
    f.write_text("{not json", encoding="utf-8")
    assert aa.main(["--file", str(f), "--canonical", "X", "--reason", "r"]) == 2


def test_unknown_alias_changes_nothing(tmp_path):
    f = tmp_path / "a.json"
    _w(f, {"aliases": [{"canonical": "Y"}]})
    before = f.read_text(encoding="utf-8")
    assert aa.archive_alias(str(f), "Z", "r") == 0
    assert f.read_text(encoding="utf-8") == before
