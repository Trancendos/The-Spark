import pytest

from spark.services.ecosystems import detect_ecosystems
from spark.services.validation import run_command
from spark.services.workspace import WorkspaceManager


@pytest.mark.parametrize("branch", ["--upload-pack=x", "-b", "a\\..\\..", "a..b", ""])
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
