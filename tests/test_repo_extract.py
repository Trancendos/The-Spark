import json

import tools.repo_extract as rx

MAP = [{"prefix": "src/auth", "pid": "PID-INF", "why": "x"}, {"prefix": "src", "pid": "PID-NXS", "why": "x"}]


def _repo(tmp_path):
    r = tmp_path / "repo"
    (r / "src" / "auth").mkdir(parents=True)
    (r / "src" / "auth" / "a.ts").write_text("a\n", encoding="utf-8")
    (r / "src" / "b.ts").write_text("b\n", encoding="utf-8")
    (r / "README.md").write_text("r\n", encoding="utf-8")
    (r / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    (r / ".vercel").mkdir()
    (r / ".vercel" / "out.js").write_text("x\n", encoding="utf-8")
    (r / "link.ts").symlink_to(r / "src" / "b.ts")
    return r


def test_assign_first_prefix_wins_and_unassigned_is_kept():
    assert rx.assign("src/auth/a.ts", MAP) == "PID-INF"
    assert rx.assign("src/b.ts", MAP) == "PID-NXS"
    assert rx.assign("README.md", MAP) == rx.UNASSIGNED
    assert rx.assign("srcx/b.ts", MAP) == rx.UNASSIGNED


def test_extract_copies_and_never_takes_secrets_links_or_build_output(tmp_path):
    repo, out = _repo(tmp_path), tmp_path / "out"
    rows, skipped = rx.extract(str(repo), "A", MAP, str(out))
    assert {r["path"] for r in rows} == {"src/auth/a.ts", "src/b.ts", "README.md"}
    assert skipped == {"secret-like name": 1, "symlink": 1}
    assert (out / "PID-INF" / "A" / "src" / "auth" / "a.ts").read_text(encoding="utf-8") == "a\n"
    assert (repo / ".env").exists()  # the source is untouched


def test_cli_writes_manifest_and_rejects_out_inside_root(tmp_path):
    repo, out = _repo(tmp_path), tmp_path / "out"
    mp = tmp_path / "map.json"
    mp.write_text(json.dumps(MAP), encoding="utf-8")
    assert rx.main(["--root", str(repo), "--label", "A", "--map", str(mp), "--out", str(out)]) == 0
    assert json.loads((out / "MANIFEST-A.json").read_text(encoding="utf-8"))["label"] == "A"
    assert rx.main(["--root", str(repo), "--label", "A", "--map", str(mp), "--out", str(repo / "x")]) == 2


def test_cli_exit_2_on_bad_map(tmp_path):
    repo = _repo(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_text('[{"prefix": 1}]', encoding="utf-8")
    assert rx.main(["--root", str(repo), "--label", "A", "--map", str(bad), "--out", str(tmp_path / "o")]) == 2


def test_unreadable_file_is_skipped_and_counted_not_fatal(tmp_path, monkeypatch):
    import os
    import tools.repo_extract as m
    r = tmp_path / "r"
    (r / "a").mkdir(parents=True)
    (r / "a" / "ok.txt").write_text("x", encoding="utf-8")
    (r / "a" / "bad.txt").write_text("y", encoding="utf-8")
    real = m._open_source

    def flaky(path):
        if path.endswith("bad.txt"):
            raise PermissionError("denied")
        return real(path)

    monkeypatch.setattr(m, "_open_source", flaky)
    rows, skipped = m.extract(str(r), "Z", [], str(tmp_path / "out"))
    assert [x["path"] for x in rows] == ["a/ok.txt"]
    assert skipped == {"unreadable": 1}
    assert not os.path.exists(tmp_path / "out" / "UNASSIGNED" / "Z" / "a" / "bad.txt")


def test_destination_failure_is_an_error_not_a_skip(tmp_path):
    import json
    r = tmp_path / "r"
    r.mkdir()
    (r / "f.txt").write_text("x", encoding="utf-8")
    out = tmp_path / "o"
    (out / "UNASSIGNED").mkdir(parents=True)
    (out / "UNASSIGNED" / "Z").write_text("blocks the folder", encoding="utf-8")
    mp = tmp_path / "m.json"
    mp.write_text(json.dumps([]), encoding="utf-8")
    assert rx.main(["--root", str(r), "--label", "Z", "--map", str(mp), "--out", str(out)]) == 2
    assert not (out / "MANIFEST-Z.json").exists()


def test_map_shapes_and_unsafe_names_are_rejected(tmp_path):
    import json
    import pytest
    for bad in (None, [1], [{"prefix": "a", "pid": "/tmp/x"}], [{"prefix": "a", "pid": "../x"}]):
        mp = tmp_path / "m.json"
        mp.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError):
            rx.load_map(str(mp))
    root = tmp_path / "r"
    root.mkdir()
    mp.write_text("[]", encoding="utf-8")
    assert rx.main(["--root", str(root), "--label", "../x", "--map", str(mp), "--out", str(tmp_path / "o")]) == 2


def test_key_names_and_ssh_folder_are_not_copied(tmp_path):
    r = tmp_path / "r"
    (r / ".ssh").mkdir(parents=True)
    (r / ".ssh" / "config").write_text("x", encoding="utf-8")
    (r / "id_ed25519").write_text("x", encoding="utf-8")
    (r / "ok.txt").write_text("x", encoding="utf-8")
    rows, skipped = rx.extract(str(r), "Z", [], str(tmp_path / "o"))
    assert [x["path"] for x in rows] == ["ok.txt"]
    assert skipped == {"secret-like name": 1}


def test_unreadable_root_and_unwritable_out_exit_2(tmp_path):
    import json
    mp = tmp_path / "map.json"
    mp.write_text(json.dumps([]), encoding="utf-8")
    missing = tmp_path / "nope"
    assert rx.main(["--root", str(missing), "--label", "Z", "--map", str(mp), "--out", str(tmp_path / "o")]) == 2
    root = tmp_path / "r"
    root.mkdir()
    blocker = tmp_path / "blocker"
    blocker.write_text("file", encoding="utf-8")
    assert rx.main(["--root", str(root), "--label", "Z", "--map", str(mp), "--out", str(blocker / "o")]) == 2


def test_failed_copy_leaves_no_partial_file_and_raises(tmp_path, monkeypatch):
    import os
    import pytest
    import tools.repo_extract as m
    r = tmp_path / "r"
    r.mkdir()
    (r / "f.txt").write_text("data", encoding="utf-8")

    def broken_copy(fsrc, fdst, *a, **k):
        fdst.write(b"par")
        raise OSError("disk full")

    monkeypatch.setattr(m.shutil, "copyfileobj", broken_copy)
    out = tmp_path / "o"
    with pytest.raises(OSError):
        m.extract(str(r), "Z", [], str(out))
    assert not os.path.exists(out / "UNASSIGNED" / "Z" / "f.txt")


def test_hardlinked_destination_never_truncates_the_source(tmp_path):
    import os
    repo, out = _repo(tmp_path), tmp_path / "out"
    dst = out / "PID-NXS" / "A" / "src" / "b.ts"
    dst.parent.mkdir(parents=True)
    os.link(repo / "src" / "b.ts", dst)
    rx.extract(str(repo), "A", MAP, str(out))
    assert (repo / "src" / "b.ts").read_text(encoding="utf-8") == "b\n"
    assert dst.read_text(encoding="utf-8") == "b\n"


def test_fifo_is_skipped_not_opened(tmp_path):
    import os
    repo, out = _repo(tmp_path), tmp_path / "out"
    os.mkfifo(repo / "events.pipe")
    _, skipped = rx.extract(str(repo), "A", MAP, str(out))
    assert skipped.get("not a regular file") == 1


def test_manifest_hardlink_into_root_is_not_overwritten(tmp_path):
    import os
    repo, out = _repo(tmp_path), tmp_path / "out"
    out.mkdir()
    os.link(repo / "README.md", out / "MANIFEST-A.json")
    map_file = tmp_path / "map.json"
    map_file.write_text(json.dumps(MAP), encoding="utf-8")
    assert rx.main(["--root", str(repo), "--label", "A", "--map", str(map_file), "--out", str(out)]) == 0
    assert (repo / "README.md").read_text(encoding="utf-8") == "r\n"
    assert json.loads((out / "MANIFEST-A.json").read_text(encoding="utf-8"))["label"] == "A"


def test_envrc_is_treated_as_secret_like(tmp_path):
    repo, out = _repo(tmp_path), tmp_path / "out"
    (repo / ".envrc").write_text("export X=1\n", encoding="utf-8")
    _, skipped = rx.extract(str(repo), "A", MAP, str(out))
    assert skipped.get("secret-like name") == 2


def test_destination_dir_blocked_by_a_file_exits_2_and_writes_no_manifest(tmp_path):
    repo, out = _repo(tmp_path), tmp_path / "out"
    (out / "PID-NXS").mkdir(parents=True)
    (out / "PID-NXS" / "A").write_text("blocker", encoding="utf-8")  # destination folder path is a regular file
    map_file = tmp_path / "map.json"
    map_file.write_text(json.dumps(MAP), encoding="utf-8")
    assert rx.main(["--root", str(repo), "--label", "A", "--map", str(map_file), "--out", str(out)]) == 2
    assert not (out / "MANIFEST-A.json").exists()
