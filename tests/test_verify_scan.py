import json
import os

import pytest

from tools import verify_scan as vs


def mk(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return str(tmp_path)


def run(tmp_path, claim):
    return vs.run_claim(dict(id="c", **claim), str(tmp_path), str(tmp_path))


def test_counts_pass_and_fail_with_the_found_number(tmp_path):
    mk(tmp_path, {"d/a.yml": "x", "d/b.yml": "x", "d/c.txt": "x", "t/x/y/z.py": "x"})
    assert run(tmp_path, {"type": "file_count", "path": "d", "suffix": ".yml", "equals": 2}).status == "PASS"
    bad = run(tmp_path, {"type": "file_count", "path": "d", "suffix": ".yml", "equals": 3})
    assert bad.status == "FAIL" and "found 2" in bad.detail
    assert run(tmp_path, {"type": "tree_count", "path": "t", "at_least": 1}).status == "PASS"
    assert run(tmp_path, {"type": "tree_count", "path": "t", "at_least": 2}).status == "FAIL"


def test_missing_checkout_is_skip_never_pass(tmp_path):
    assert run(tmp_path, {"type": "path_exists", "path": "nope"}).status == "SKIP"


def test_empty_repo_means_only_dot_git(tmp_path):
    mk(tmp_path, {"e/.git/HEAD": "x", "f/.git/HEAD": "x", "f/README.md": "x"})
    assert run(tmp_path, {"type": "empty_repo", "path": "e"}).status == "PASS"
    assert run(tmp_path, {"type": "empty_repo", "path": "f"}).status == "FAIL"


def test_secret_names_are_found_at_any_depth_including_key_files(tmp_path):
    mk(tmp_path, {"r/a/b/.env": "x", "s/ok.txt": "x", "k/x.pem": "x"})
    claim = {"type": "absent_names", "names": [".env"]}
    assert run(tmp_path, dict(claim, path="r")).status == "FAIL"
    assert run(tmp_path, dict(claim, path="s")).status == "PASS"
    assert run(tmp_path, dict(claim, path="k")).status == "FAIL"


def test_text_checks_both_directions(tmp_path):
    mk(tmp_path, {"f.py": "def a():\n    scan(x)\n"})
    assert run(tmp_path, {"type": "text_present", "path": "f.py", "pattern": "scan\\("}).status == "PASS"
    assert run(tmp_path, {"type": "text_present", "path": "f.py", "pattern": "nope"}).status == "FAIL"
    assert run(tmp_path, {"type": "text_absent", "path": "f.py", "patterns": ["nope"]}).status == "PASS"
    assert run(tmp_path, {"type": "text_absent", "path": "f.py", "patterns": ["scan"]}).status == "FAIL"


def test_json_count_and_invalid_json(tmp_path):
    mk(tmp_path, {"a.json": json.dumps([{"exists": True}, {"exists": False}, {"exists": True}]), "bad.json": "{"})
    assert run(tmp_path, {"type": "json_count", "path": "a.json", "field": "exists", "equals_value": True, "equals": 2}).status == "PASS"
    assert run(tmp_path, {"type": "json_count", "path": "bad.json", "field": "x", "equals_value": 1, "equals": 0}).status == "SKIP"


def test_patch_applies_uses_git_and_reports_a_failure(tmp_path):
    import subprocess

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "a.txt").write_text("one\n")
    good = tmp_path / "good.patch"
    good.write_text("--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-one\n+two\n")
    bad = tmp_path / "bad.patch"
    bad.write_text("--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-zzz\n+two\n")
    base = str(tmp_path)
    assert vs.run_claim({"id": "p", "type": "patch_applies", "patch": "good.patch", "repo": "repo"}, base, base).status == "PASS"
    assert vs.run_claim({"id": "p", "type": "patch_applies", "patch": "bad.patch", "repo": "repo"}, base, base).status == "FAIL"
    assert vs.run_claim({"id": "p", "type": "patch_applies", "patch": "none.patch", "repo": "repo"}, base, base).status == "SKIP"


def test_unknown_type_and_bad_claims_files_are_typed_errors(tmp_path):
    mk(tmp_path, {"x": "x"})
    with pytest.raises(vs.VerifyError, match="unknown check type"):
        run(tmp_path, {"type": "wat", "path": "x"})
    with pytest.raises(vs.VerifyError, match="equals or at_least"):
        run(tmp_path, {"type": "tree_count", "path": "x"})
    for body in ("{", "{}", json.dumps({"claims": [{"id": "a"}, {"id": "a"}]})):
        (tmp_path / "c.json").write_text(body)
        with pytest.raises(vs.VerifyError):
            vs.load_claims(str(tmp_path / "c.json"))
    with pytest.raises(vs.VerifyError, match="cannot read"):
        vs.load_claims(str(tmp_path / "missing.json"))


def test_cli_exit_codes(tmp_path, capsys):
    mk(tmp_path, {"d/a.yml": "x"})
    claims = tmp_path / "c.json"
    claims.write_text(json.dumps({"claims": [{"id": "a", "type": "file_count", "path": "d", "equals": 1}]}))
    assert vs.main(["--claims", str(claims), "--base", str(tmp_path)]) == 0
    claims.write_text(json.dumps({"claims": [{"id": "a", "type": "file_count", "path": "d", "equals": 9}]}))
    assert vs.main(["--claims", str(claims), "--base", str(tmp_path)]) == 1
    assert vs.main(["--claims", str(tmp_path / "nope.json"), "--base", str(tmp_path)]) == 2


def test_the_shipped_claims_file_is_valid():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    claims = vs.load_claims(os.path.join(here, "config/scan-claims.json"))
    assert len(claims) >= 15


def test_a_path_the_os_refuses_to_stat_is_skipped_not_passed(tmp_path, monkeypatch):
    def boom(_):
        raise PermissionError("denied")

    monkeypatch.setattr(vs.os.path, "exists", boom)
    assert run(tmp_path, {"type": "path_exists", "path": "anything"}).status == "SKIP"


def test_unreadable_or_truncated_input_is_skip_not_pass(tmp_path, monkeypatch):
    import tools.verify_scan as vs
    (tmp_path / "f.txt").write_text("SECRET", encoding="utf-8")
    monkeypatch.setattr(vs, "_READ_LIMIT", 3)
    r = vs.run_claim({"id": "c", "type": "text_absent", "path": "f.txt", "patterns": ["SECRET"]}, str(tmp_path), str(tmp_path))
    assert r.status == "SKIP"


def test_unlistable_directory_makes_tree_and_absent_claims_skip(tmp_path, monkeypatch):
    import tools.verify_scan as vs

    (tmp_path / "d").mkdir()

    def failing_walk(root, onerror=None, **kw):
        onerror(PermissionError("denied"))
        return iter(())

    monkeypatch.setattr(vs.os, "walk", failing_walk)
    base = str(tmp_path)
    for claim in ({"id": "t", "type": "tree_count", "path": "d", "equals": 0}, {"id": "a", "type": "absent_names", "path": "d", "names": [".env"]}):
        r = vs.run_claim(claim, base, base)
        assert r.status == "SKIP" and "incomplete scan" in r.detail
