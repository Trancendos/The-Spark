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
    real = m.sha256_of

    def flaky(path):
        if path.endswith("bad.txt"):
            raise PermissionError("denied")
        return real(path)

    monkeypatch.setattr(m, "sha256_of", flaky)
    rows, skipped = m.extract(str(r), "Z", [], str(tmp_path / "out"))
    assert [x["path"] for x in rows] == ["a/ok.txt"]
    assert skipped == {"unreadable": 1}
    assert not os.path.exists(tmp_path / "out" / "UNASSIGNED" / "Z" / "a" / "bad.txt")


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
