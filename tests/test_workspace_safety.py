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
