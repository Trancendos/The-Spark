import json

import tools.repo_forensics as rf

# Fixture layout: src/a.py has 2 lines, src/test_a.py has 2 lines; node_modules must be ignored.
A_PY_LINES = 2
TEST_PY_LINES = 2
EXPECTED_PY_LINES = A_PY_LINES + TEST_PY_LINES
IGNORED_JS_LINES = 50


def _repo(root):
    root.mkdir(exist_ok=True)
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (root / "src" / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    (root / "Dockerfile").write_text("FROM python\n", encoding="utf-8")
    (root / "package.json").write_text('{"name": "x", "dependencies": {"stripe": "1"}}', encoding="utf-8")
    (root / "README.md").write_text("# Demo\nUses Stripe.\n", encoding="utf-8")
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "skip.js").write_text("var z;\n" * IGNORED_JS_LINES, encoding="utf-8")
    return root


def test_measures_what_it_can_count(tmp_path):
    rep = rf.scan(str(_repo(tmp_path / "repo")))
    assert rep["lines_by_language"]["Python"] == EXPECTED_PY_LINES
    assert rep["code_lines"] == EXPECTED_PY_LINES  # node_modules is skipped
    assert rep["tests"] == 1 and rep["dockerfiles"] == 1 and rep["ci_files"] == 1
    assert rep["manifests"] == ["package.json"]
    assert rep["paid_service_mentions"].get("stripe", 0) >= 1
    assert rep["readme_head"].startswith("# Demo")


def test_empty_repo_reports_zeroes_not_errors(tmp_path):
    rep = rf.scan(str(tmp_path))
    assert rep["code_lines"] == 0
    assert rep["files_by_language"] == {} and rep["manifests"] == []
    assert rep["readme_head"] is None and rep["licence"] is None
    assert rep["tests"] == 0 and rep["dockerfiles"] == 0 and rep["ci_files"] == 0


def test_empty_source_file_counts_as_a_file_with_no_lines(tmp_path):
    (tmp_path / "empty.py").write_text("", encoding="utf-8")
    rep = rf.scan(str(tmp_path))
    assert rep["files_by_language"]["Python"] == 1
    assert rep["lines_by_language"]["Python"] == 0


def test_repo_without_readme_or_manifest(tmp_path):
    (tmp_path / "main.go").write_text("package main\n", encoding="utf-8")
    rep = rf.scan(str(tmp_path))
    assert rep["readme_head"] is None and rep["manifests"] == []
    assert rep["code_lines"] == 1


def test_cli_writes_report_and_bad_root_exits_2(tmp_path):
    repo = _repo(tmp_path / "repo")
    out = tmp_path / "r.json"
    assert rf.main(["--root", str(repo), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["code_lines"] == EXPECTED_PY_LINES
    bad = tmp_path / "bad.json"
    assert rf.main(["--root", str(tmp_path / "missing"), "--out", str(bad)]) == 2
    assert not bad.exists()


def test_top_level_figures_count_code_only(tmp_path):
    repo = _repo(tmp_path / "repo")
    (repo / "docs").mkdir()
    (repo / "docs" / "big.md").write_text("line\n" * IGNORED_JS_LINES, encoding="utf-8")
    rep = rf.scan(str(repo))
    assert "docs" not in rep["top_level_code_lines"]
    assert rep["top_level_code_lines"]["src"] == EXPECTED_PY_LINES


def test_unreadable_readme_does_not_abort_scan(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "repo")
    real_open = open

    def flaky_open(path, *a, **kw):
        if str(path).endswith("README.md"):
            raise PermissionError("denied")
        return real_open(path, *a, **kw)

    monkeypatch.setattr("builtins.open", flaky_open)
    rep = rf.scan(str(repo))
    assert rep["readme_head"] is None
    assert rep["code_lines"] == EXPECTED_PY_LINES


def test_symlinks_are_never_followed(tmp_path):
    repo = _repo(tmp_path / "repo")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET\n", encoding="utf-8")
    (repo / "README.md").unlink()
    (repo / "README.md").symlink_to(secret)
    (repo / "loop.py").symlink_to("/dev/zero")
    rep = rf.scan(str(repo))
    assert rep["readme_head"] is None
    assert rep["symlinks_skipped"] == 2
    assert rep["code_lines"] == EXPECTED_PY_LINES


def test_licence_ci_and_compose_are_classified_precisely(tmp_path):
    repo = tmp_path / "repo"
    (repo / "third_party").mkdir(parents=True)
    (repo / "third_party" / "LICENSE").write_text("dep\n", encoding="utf-8")
    (repo / ".github").mkdir()
    (repo / ".github" / "CODEOWNERS").write_text("* @x\n", encoding="utf-8")
    (repo / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    rep = rf.scan(str(repo))
    assert rep["licence"] is None and rep["nested_licences"] == [str(__import__("pathlib").Path("third_party") / "LICENSE")]
    assert rep["ci_files"] == 0 and rep["dockerfiles"] == 0 and rep["compose_files"] == 1


def test_oversized_source_is_reported_not_silent(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "repo")
    monkeypatch.setattr(rf, "MAX_BYTES", 5)
    rep = rf.scan(str(repo))
    assert rep["oversized_files_not_counted"] and rep["totals_complete"] is False


def test_vendor_is_skipped_and_c_is_counted(tmp_path):
    repo = tmp_path / "repo"
    (repo / "vendor").mkdir(parents=True)
    (repo / "vendor" / "v.py").write_text("x\n" * IGNORED_JS_LINES, encoding="utf-8")
    (repo / "main.c").write_text("int main(){}\n", encoding="utf-8")
    rep = rf.scan(str(repo))
    assert rep["lines_by_language"] == {"C": 1}


def test_out_inside_root_is_rejected_and_nothing_overwritten(tmp_path):
    repo = _repo(tmp_path / "repo")
    target = repo / "package.json"
    before = target.read_text(encoding="utf-8")
    assert rf.main(["--root", str(repo), "--out", str(target)]) == 2
    assert target.read_text(encoding="utf-8") == before


def test_unreadable_subdirectory_is_skipped_not_fatal(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "repo")
    (repo / "locked").mkdir()
    (repo / "locked" / "z.py").write_text("z = 1\n", encoding="utf-8")
    real_scandir = rf.os.scandir

    def flaky_scandir(path="."):
        if str(path).endswith("locked"):
            raise PermissionError(13, "denied", str(path))
        return real_scandir(path)

    monkeypatch.setattr(rf.os, "scandir", flaky_scandir)
    rep = rf.scan(str(repo))
    assert rep["unreadable_files_skipped"] >= 1 and rep["totals_complete"] is False
    assert rep["code_lines"] == EXPECTED_PY_LINES


def test_unreadable_extensionless_readme_marks_totals_incomplete(tmp_path, monkeypatch):
    import tools.repo_forensics as rf
    (tmp_path / "README").write_text("hi", encoding="utf-8")
    real = open

    def deny(path, *a, **k):
        if str(path).endswith("README"):
            raise PermissionError("denied")
        return real(path, *a, **k)

    monkeypatch.setattr("builtins.open", deny)
    rep = rf.scan(str(tmp_path))
    assert rep["readme_head"] is None
    assert rep["unreadable_files_skipped"] >= 1 and rep["totals_complete"] is False
