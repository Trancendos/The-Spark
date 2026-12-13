import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import location_tree as lt  # noqa: E402

CAT = "| # | Location | PID | Pillar |\n|---|---|---|---|\n| 1 | The Cryptex | PID-CRX | Security |\n"


def _w(p, text="x"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        fh.write(text)


def _setup(tmp_path):
    (tmp_path / "cat.md").write_text(CAT)
    _w(str(tmp_path / "prof" / "cryptex.md"), "# Cryptex PID-CRX")
    _w(str(tmp_path / "code" / "PID-CRX" / "repo" / "a.py"), "print(1)")
    _w(str(tmp_path / "code" / "PID-CRX" / "repo" / ".env"), "SECRET=1")
    _w(str(tmp_path / "docs" / "PID-CRX" / "pack" / "n.md"), "notes")
    _w(str(tmp_path / "code" / "PID-ZZZ" / "r" / "b.py"), "print(2)")
    return ["--catalogue", str(tmp_path / "cat.md"), "--profiles", str(tmp_path / "prof"),
            "--code-root", str(tmp_path / "code"), "--docs-root", str(tmp_path / "docs"), "--out", str(tmp_path / "out")]


def test_populated_tree_skips_secrets_and_never_makes_empty_folders(tmp_path, capsys):
    assert lt.main(_setup(tmp_path)) == 0
    out = tmp_path / "out" / "The Cryptex"
    assert (out / "Application" / "repo" / "a.py").exists()
    assert not (out / "Application" / "repo" / ".env").exists()
    assert (out / "Documentation" / "01_Location_Profile" / "cryptex.md").exists()
    assert (out / "Documentation" / "02_Research_Packs" / "pack" / "n.md").exists()
    assert not (out / "Processing").exists()  # empty skeleton is never created
    rep = json.loads(capsys.readouterr().out)
    assert rep["counters"]["secret_like_skipped"] == 1 and rep["unassigned_pids"] == ["PID-ZZZ"]
    assert (tmp_path / "out" / "UNASSIGNED" / "PID-ZZZ" / "Application" / "r" / "b.py").exists()


def test_manifest_has_hashes_and_pack_parts_are_written(tmp_path, capsys):
    args = _setup(tmp_path) + ["--pack", str(tmp_path / "parts"), "--max-mb", "1"]
    assert lt.main(args) == 0
    m = json.load(open(tmp_path / "out" / "The Cryptex" / "FILING-MANIFEST.json"))
    assert all(len(f["sha256"]) == 64 for f in m["files"]) and m["pid"] == "PID-CRX"
    assert any(n.startswith("The_Cryptex_part") for n in os.listdir(tmp_path / "parts"))


def test_missing_root_and_bad_catalogue_exit_2(tmp_path):
    args = _setup(tmp_path)
    (tmp_path / "cat.md").write_text("no rows here")
    assert lt.main(args) == 2
    (tmp_path / "cat.md").write_text(CAT)
    args[args.index("--code-root") + 1] = str(tmp_path / "nope")
    assert lt.main(args) == 2


def test_source_is_never_modified(tmp_path):
    args = _setup(tmp_path)
    src = tmp_path / "code" / "PID-CRX" / "repo" / "a.py"
    before = src.read_text()
    lt.main(args)
    assert src.read_text() == before and src.exists()


def test_dot_dot_location_name_is_rejected_so_nothing_escapes_out(tmp_path):
    args = _setup(tmp_path)
    (tmp_path / "cat.md").write_text("| 1 | .. | PID-CRX | x |\n")
    assert lt.main(args) == 2
    assert not (tmp_path / "Application").exists()


def test_manifest_link_is_replaced_not_written_through(tmp_path):
    args = _setup(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_text("keep")
    link = tmp_path / "out" / "The Cryptex" / "FILING-MANIFEST.json"
    os.makedirs(link.parent)
    os.link(victim, link)
    assert lt.main(args) == 0
    assert victim.read_text() == "keep"
