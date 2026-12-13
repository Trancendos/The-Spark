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


def test_json_writer_replaces_a_hardlink_instead_of_writing_through(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_text("keep")
    link = tmp_path / "m.json"
    os.link(victim, link)
    lt.write_json_atomic(str(link), {"a": 1})
    assert victim.read_text() == "keep" and json.load(open(link)) == {"a": 1}


def test_stale_output_is_refused(tmp_path):
    args = _setup(tmp_path)
    os.makedirs(tmp_path / "out" / "The Cryptex")
    (tmp_path / "out" / "The Cryptex" / "old.txt").write_text("stale")
    assert lt.main(args) == 2


def test_overlapping_input_and_output_are_refused(tmp_path):
    args = _setup(tmp_path)
    args[args.index("--out") + 1] = str(tmp_path / "code" / "PID-CRX" / "repo")
    assert lt.main(args) == 2
    args = _setup(tmp_path)
    args += ["--pack", str(tmp_path / "out" / "parts")]
    assert lt.main(args) == 2


def test_symlinked_ancestor_cannot_redirect_a_write(tmp_path):
    out = tmp_path / "out"
    outside = tmp_path / "outside"
    outside.mkdir()
    out.mkdir()
    os.symlink(outside, out / "Application")
    src = tmp_path / "a.py"
    src.write_text("x")
    try:
        lt.copy_into(str(src), str(out / "Application" / "a.py"), "Application/a.py", [],
                     {"copied": 0, "secret_like_skipped": 0, "not_regular_skipped": 0, "unreadable": 0}, str(out))
    except OSError:
        pass
    else:
        raise AssertionError("write through a symlinked ancestor was allowed")
    assert not (outside / "a.py").exists()


def test_same_secret_names_as_the_staging_tool_are_skipped(tmp_path, capsys):
    args = _setup(tmp_path)
    for n in ("credentials.json", "id_dsa", "secret-prod.json"):
        _w(str(tmp_path / "docs" / "PID-CRX" / "pack" / n), "x")
    _w(str(tmp_path / "docs" / "PID-CRX" / "pack" / ".ssh" / "config"), "x")
    assert lt.main(args) == 0
    pack_dir = tmp_path / "out" / "The Cryptex" / "Documentation" / "02_Research_Packs" / "pack"
    assert sorted(os.listdir(pack_dir)) == ["n.md"]


def test_hash_is_of_the_bytes_written(tmp_path):
    import hashlib
    src = tmp_path / "a.bin"
    src.write_bytes(b"abc" * 1000)
    rec = []
    lt.copy_into(str(src), str(tmp_path / "o" / "a.bin"), "a.bin", rec,
                 {"copied": 0, "secret_like_skipped": 0, "not_regular_skipped": 0, "unreadable": 0}, str(tmp_path / "o"))
    assert rec[0]["sha256"] == hashlib.sha256((tmp_path / "o" / "a.bin").read_bytes()).hexdigest()


def test_parts_are_split_by_real_compressed_size(tmp_path):
    out = tmp_path / "out" / "Loc"
    out.mkdir(parents=True)
    for n in range(4):
        (out / ("r%d.bin" % n)).write_bytes(os.urandom(300_000))  # incompressible
    parts = lt.pack(str(tmp_path / "out"), str(tmp_path / "parts"), 700_000)
    assert len(parts) >= 2 and all(p["bytes"] <= 700_000 for p in parts)
    assert sum(p["files"] for p in parts) == 4
    assert not [n for n in os.listdir(tmp_path / "parts") if n.endswith(".tmp")]


def test_locations_that_clean_to_one_folder_or_archive_name_are_rejected(tmp_path):
    for rows in ("| 1 | A:B | PID-AAA | S |\n| 2 | A?B | PID-BBB | S |\n",
                 "| 1 | The Cryptex | PID-AAA | S |\n| 2 | The_Cryptex | PID-BBB | S |\n",
                 "| 1 | Unassigned | PID-AAA | S |\n"):
        cat = tmp_path / "c.md"
        cat.write_text("| # | Location | PID | Pillar |\n|---|---|---|---|\n" + rows)
        try:
            lt.load_catalogue(str(cat))
        except ValueError:
            continue
        raise AssertionError("collision accepted: " + rows)


def test_empty_build_packs_to_zero_parts_and_unlistable_dirs_are_counted(tmp_path, capsys):
    (tmp_path / "cat.md").write_text(CAT)
    (tmp_path / "prof").mkdir()
    args = ["--catalogue", str(tmp_path / "cat.md"), "--profiles", str(tmp_path / "prof"),
            "--out", str(tmp_path / "out"), "--pack", str(tmp_path / "parts")]
    assert lt.main(args) == 0 and json.loads(capsys.readouterr().out)["parts"] == 0
    src = tmp_path / "code" / "PID-CRX" / "r"
    _w(str(src / "ok" / "a.py"))
    (src / "locked").mkdir()
    counters = {"copied": 0, "secret_like_skipped": 0, "not_regular_skipped": 0, "unreadable": 0}
    os.chmod(src / "locked", 0)
    try:
        lt.copy_tree(str(src), str(tmp_path / "dst"), "A", [], counters, str(tmp_path / "dst"))
    finally:
        os.chmod(src / "locked", 0o700)
    if os.geteuid() != 0:  # root can list anything, so the permission trap only bites for other users
        assert counters["unreadable"] == 1
    assert counters["copied"] == 1
