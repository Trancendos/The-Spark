import pytest

from spark.services.ecosystems import detect_ecosystems
from spark.services.validation import run_command
from spark.services.workspace import WorkspaceManager


@pytest.mark.parametrize("branch", ["--upload-pack=x", "-b", "a\\..\\..", "a..b", "a:b", ""])
def test_unsafe_branch_names_are_rejected(branch):
    with pytest.raises(ValueError):
        WorkspaceManager._check_ref_and_url(branch)


@pytest.mark.parametrize("url", ["ext::sh -c id", "--upload-pack=x", "file:///etc"])
def test_unsafe_clone_urls_are_rejected(url):
    with pytest.raises(ValueError):
        WorkspaceManager._check_ref_and_url("main", url)


def test_safe_values_pass():
    WorkspaceManager._check_ref_and_url("feature/x", "https://example.com/o/r.git")


def test_timeout_is_reported_not_raised(tmp_path):
    import sys

    r = run_command(tmp_path, "t", f"{sys.executable} -c 'import time; time.sleep(5)'", timeout=1)
    assert not r.passed and r.returncode == 124


def test_pnpm_lockfile_without_workspace_file_is_detected(tmp_path):
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / "pnpm-lock.yaml").write_text("")
    assert [e["manager"] for e in detect_ecosystems(tmp_path)] == ["pnpm"]


def test_unreadable_pyproject_does_not_abort_detection(tmp_path, monkeypatch):
    import pathlib

    (tmp_path / "pyproject.toml").write_text("[project]")
    (tmp_path / "package.json").write_text("{}")
    real = pathlib.Path.read_text

    def deny(self, *a, **k):
        if self.name == "pyproject.toml":
            raise OSError("denied")
        return real(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "read_text", deny)
    assert "npm" in [e["manager"] for e in detect_ecosystems(tmp_path)]


def test_gradle_uses_wrapper_when_present_else_system_gradle(tmp_path):
    (tmp_path / "build.gradle").write_text("")
    bare = next(e for e in detect_ecosystems(tmp_path) if e["manager"] == "gradle")
    assert bare["build_command"].startswith("gradle ") and "gradlew" not in bare["build_command"]
    wrapper = tmp_path / "gradlew"
    wrapper.write_text("#!/bin/sh\n")
    wrapper.chmod(0o755)
    with_wrapper = next(e for e in detect_ecosystems(tmp_path) if e["manager"] == "gradle")
    assert with_wrapper["build_command"].startswith("./gradlew ")
    wrapper.chmod(0o644)
    assert next(e for e in detect_ecosystems(tmp_path) if e["manager"] == "gradle")["test_command"].startswith("sh gradlew ")


def test_changed_clone_url_repoints_origin(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "remote", "add", "origin", "https://old.example/o/r.git"], check=True)
    WorkspaceManager._sync_remote(tmp_path, "https://new.example/o/r.git")
    url = subprocess.run(["git", "-C", str(tmp_path), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    assert url == "https://new.example/o/r.git"


def test_missing_origin_is_added(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    WorkspaceManager._sync_remote(tmp_path, "https://new.example/o/r.git")
    assert "new.example" in subprocess.run(["git", "-C", str(tmp_path), "remote", "get-url", "origin"], capture_output=True, text=True).stdout


def test_remote_sync_failure_does_not_leak_the_url(tmp_path):
    from spark.services.workspace import WorkspaceError

    not_a_repo = tmp_path / "missing"
    with pytest.raises(WorkspaceError) as err:
        WorkspaceManager._sync_remote(not_a_repo, "https://user:s3cret@example.com/o/r.git")
    assert "s3cret" not in str(err.value) and "example.com" not in str(err.value)


def test_clone_failure_is_wrapped_and_credentials_are_scrubbed(tmp_path):
    from spark.services.workspace import WorkspaceError

    manager = WorkspaceManager(tmp_path)
    with pytest.raises(WorkspaceError) as err:
        manager.clone_or_refresh("o/r", "https://user:s3cretpw@127.0.0.1:1/o/r.git")
    assert "s3cretpw" not in str(err.value) and "clone failed" in str(err.value)


def test_worktree_failure_is_wrapped(tmp_path):
    from spark.services.workspace import Workspace, WorkspaceError

    manager = WorkspaceManager(tmp_path)
    (tmp_path / "ws").mkdir()
    with pytest.raises(WorkspaceError):
        manager.create_repair_worktree(Workspace("k", tmp_path / "ws"), "fix/x")


def test_missing_git_binary_is_a_workspace_error_on_remote_sync(tmp_path, monkeypatch):
    import subprocess
    from spark.services.workspace import WorkspaceError, WorkspaceManager

    def boom(*a, **k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(WorkspaceError):
        WorkspaceManager._sync_remote(tmp_path, "https://example.com/x.git")


def test_rmtree_failure_is_a_workspace_error(tmp_path, monkeypatch):
    import shutil
    from spark.services.workspace import WorkspaceError, WorkspaceManager

    def boom(*a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(shutil, "rmtree", boom)
    with pytest.raises(WorkspaceError):
        WorkspaceManager._remove_tree(tmp_path)


def test_mkdir_failures_are_workspace_errors(tmp_path):
    from spark.services.workspace import Workspace, WorkspaceError, WorkspaceManager

    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(WorkspaceError):
        WorkspaceManager(blocker / "sub")
    mgr = WorkspaceManager(tmp_path / "root")
    (mgr.root / "_repairs").write_text("a file where the directory should be")
    with pytest.raises(WorkspaceError):
        mgr.create_repair_worktree(Workspace("k", tmp_path), "fix-1")


def test_git_binary_missing_in_git_helper_is_a_workspace_error(monkeypatch):
    import subprocess
    from spark.services import workspace as w

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("git")))
    with pytest.raises(w.WorkspaceError) as err:
        w._git("fetch", "fetch")
    assert "could not run" in str(err.value) and "FileNotFoundError" in str(err.value)


def _local_remote(tmp_path):
    import subprocess

    src = tmp_path / "src"
    src.mkdir()
    run = lambda *a: subprocess.run(["git", *a], cwd=src, check=True, capture_output=True, text=True)  # noqa: E731
    run("init", "-q", "-b", "main")
    run("config", "user.email", "t@example.invalid")
    run("config", "user.name", "t")
    (src / "f.txt").write_text("1")
    run("add", "-A")
    run("commit", "-q", "-m", "one")
    return src


def test_clone_refresh_and_repair_worktree_against_a_real_local_repo(tmp_path, monkeypatch):
    """Runs the real git paths: fresh clone, refresh of an existing clone, worktree creation, stale-worktree removal."""
    from spark.services.workspace import WorkspaceManager

    monkeypatch.setattr(WorkspaceManager, "_check_ref_and_url", staticmethod(lambda *a, **k: None))  # file:// is rejected in production
    src = _local_remote(tmp_path)
    mgr = WorkspaceManager(tmp_path / "ws")
    ws = mgr.clone_or_refresh("o/r", str(src))
    assert (ws.path / "f.txt").read_text() == "1"
    ws2 = mgr.clone_or_refresh("o/r", str(src))  # existing clone: sync remote, fetch, checkout, reset
    assert ws2.path == ws.path
    wt = mgr.create_repair_worktree(ws, "fix/one")
    assert (wt / "f.txt").exists()
    import shutil
    shutil.rmtree(wt)
    from spark.services.workspace import WorkspaceError
    with pytest.raises(WorkspaceError):
        mgr.create_repair_worktree(ws, "fix/one")  # branch already exists: git fails -> typed error, not a crash


def test_refresh_of_a_missing_branch_is_a_workspace_error(tmp_path, monkeypatch):
    from spark.services.workspace import WorkspaceError, WorkspaceManager

    monkeypatch.setattr(WorkspaceManager, "_check_ref_and_url", staticmethod(lambda *a, **k: None))
    src = _local_remote(tmp_path)
    mgr = WorkspaceManager(tmp_path / "ws")
    mgr.clone_or_refresh("o/r", str(src))
    with pytest.raises(WorkspaceError):
        mgr.clone_or_refresh("o/r", str(src), branch="nope")


def test_refresh_after_default_branch_change(tmp_path, monkeypatch):
    """A shallow clone fetches only its original branch; when the provider's default branch
    changes, refresh must fetch the new branch instead of failing checkout forever."""
    import subprocess

    monkeypatch.setattr(WorkspaceManager, "_check_ref_and_url", staticmethod(lambda *a, **k: None))  # file:// is rejected in production
    src = _local_remote(tmp_path)
    run = lambda *a: subprocess.run(["git", *a], cwd=src, check=True, capture_output=True, text=True)  # noqa: E731
    run("checkout", "-q", "-b", "trunk")
    (src / "f.txt").write_text("2")
    run("commit", "-q", "-am", "two")
    run("checkout", "-q", "main")
    url = f"file://{src}"  # file:// forces transport, so --depth 1 / single-branch really apply
    mgr = WorkspaceManager(tmp_path / "ws")
    ws = mgr.clone_or_refresh("o/r", url, branch="main")
    assert (ws.path / "f.txt").read_text() == "1"
    ws2 = mgr.clone_or_refresh("o/r", url, branch="trunk")  # default branch changed upstream
    assert ws2.path == ws.path and (ws2.path / "f.txt").read_text() == "2"
    ws3 = mgr.clone_or_refresh("o/r", url, branch="main")  # and back again
    assert (ws3.path / "f.txt").read_text() == "1"


def test_stale_non_git_directory_is_replaced_by_a_fresh_clone(tmp_path, monkeypatch):
    from spark.services.workspace import WorkspaceManager

    monkeypatch.setattr(WorkspaceManager, "_check_ref_and_url", staticmethod(lambda *a, **k: None))
    src = _local_remote(tmp_path)
    mgr = WorkspaceManager(tmp_path / "ws")
    stale = mgr.root / mgr._key("o/r")
    stale.mkdir()
    (stale / "junk.txt").write_text("x")  # exists but has no .git
    ws = mgr.clone_or_refresh("o/r", str(src))
    assert (ws.path / "f.txt").exists() and not (ws.path / "junk.txt").exists()


def test_repair_worktree_path_escape_and_existing_target(tmp_path, monkeypatch):
    from spark.services.workspace import Workspace, WorkspaceManager

    monkeypatch.setattr(WorkspaceManager, "_check_ref_and_url", staticmethod(lambda *a, **k: None))
    src = _local_remote(tmp_path)
    mgr = WorkspaceManager(tmp_path / "ws")
    ws = mgr.clone_or_refresh("o/r", str(src))
    with pytest.raises(ValueError):
        mgr.create_repair_worktree(Workspace("../escape", ws.path), "fix-x")
    leftover = mgr.root / "_repairs" / f"{ws.repo_key}-fix-two"
    leftover.mkdir(parents=True)
    (leftover / "old.txt").write_text("old")
    wt = mgr.create_repair_worktree(ws, "fix-two")  # existing target is removed, then re-created by git
    assert (wt / "f.txt").exists() and not (wt / "old.txt").exists()
