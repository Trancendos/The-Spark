from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import re
import shutil
import subprocess

from spark.core.config import settings


class WorkspaceError(RuntimeError):
    """A git step failed. The message names the step but never the URL, which may embed credentials."""


def _exists(path) -> bool:
    """Path.exists with a typed failure instead of a raw OSError (e.g. permission denied on a parent)."""
    try:
        return path.exists()
    except OSError as exc:
        raise WorkspaceError(f"cannot inspect {path.name}: {type(exc).__name__}") from None


def _git(step: str, *args: str) -> None:
    """Run one git step; failures raise WorkspaceError naming the step and git's own message, never the command line."""
    try:
        subprocess.run(["git", *args], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip().splitlines()[-1:] or [""]
        raise WorkspaceError(f"git {step} failed (exit {exc.returncode}): {_scrub(detail[0])}") from None
    except OSError as exc:
        raise WorkspaceError(f"git {step} could not run: {type(exc).__name__}") from None


def _scrub(text: str) -> str:
    """Remove any user:password@ credentials git echoes back in its error text."""
    return re.sub(r"(https?|ssh)://[^/@\s]+@", r"\1://", text)


@dataclass(frozen=True)
class Workspace:
    repo_key: str
    path: Path


class WorkspaceManager:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or settings.workspace_root)
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise WorkspaceError(f"cannot create workspace root {self.root.name}: {type(exc).__name__}") from None

    def _key(self, full_name: str) -> str:
        digest = hashlib.sha256(full_name.encode()).hexdigest()[:10]
        return f"{full_name.replace('/', '__')}-{digest}"

    @staticmethod
    def _check_ref_and_url(branch: str, clone_url: str | None = None) -> None:
        """Reject values git could read as options or as a non-network transport (e.g. ``ext::``).

        Clone URLs are deliberately HTTPS/SSH only: plain ``http://`` would send any embedded credential in clear text.
        """
        if not branch or branch.startswith("-") or "\\" in branch or ".." in branch or ":" in branch or any(c.isspace() for c in branch):
            raise ValueError(f"unsafe branch name {branch!r}")
        if clone_url is not None and not clone_url.startswith(("https://", "ssh://", "git@")):
            raise ValueError("unsafe clone URL: only https://, ssh:// and git@ are accepted")

    @staticmethod
    def _remove_tree(path: Path) -> None:
        """Remove a stale workspace directory; a permission or in-use failure becomes a WorkspaceError, not a bare OSError."""
        try:
            shutil.rmtree(path)
        except OSError as exc:
            raise WorkspaceError(f"could not remove stale workspace {path.name}: {type(exc).__name__}") from None

    @staticmethod
    def _sync_remote(path: Path, clone_url: str) -> None:
        """Point ``origin`` at the current clone URL, so a repository that moved or changed protocol is not fetched from its old remote."""
        try:
            current = subprocess.run(["git", "-C", str(path), "remote", "get-url", "origin"], capture_output=True, text=True)
        except OSError as exc:
            raise WorkspaceError(f"git remote get-url could not run: {type(exc).__name__}") from None
        if current.returncode == 0 and current.stdout.strip() == clone_url:
            return
        action = "add" if current.returncode != 0 else "set-url"
        try:
            subprocess.run(["git", "-C", str(path), "remote", action, "origin", clone_url], check=True, capture_output=True, text=True)
        except (subprocess.CalledProcessError, OSError) as exc:
            raise WorkspaceError(f"git remote {action} failed for workspace {path.name}: {type(exc).__name__}") from None

    def clone_or_refresh(self, full_name: str, clone_url: str, branch: str = "main") -> Workspace:
        self._check_ref_and_url(branch, clone_url)
        key = self._key(full_name)
        path = self.root / key
        if _exists(path) and _exists(path / ".git"):
            self._sync_remote(path, clone_url)
            _git("fetch", "-C", str(path), "fetch", "--all", "--prune")
            # A shallow clone's fetch refspec covers only the branch it was cloned with, so if the
            # provider's default branch has changed since, the new branch has no remote-tracking ref
            # and checkout fails on every refresh. Fetch the requested branch into its
            # remote-tracking ref explicitly (keeping the clone shallow when it already is).
            depth = ["--depth", "1"] if _exists(path / ".git" / "shallow") else []
            _git("fetch", "-C", str(path), "fetch", *depth, "origin",
                 f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
            # -B, not plain checkout: DWIM guessing will not create a local branch from a
            # remote-tracking ref outside the clone's fetch refspec. The workspace is a managed
            # mirror (reset --hard below), so resetting the local branch to origin is intended.
            _git("checkout", "-C", str(path), "checkout", "-B", branch, f"origin/{branch}")
            _git("reset", "-C", str(path), "reset", "--hard", f"origin/{branch}")
        else:
            if _exists(path):
                self._remove_tree(path)
            _git("clone", "clone", "--depth", "1", "--branch", branch, "--", clone_url, str(path))
        return Workspace(key, path)

    def create_repair_worktree(self, workspace: Workspace, branch_name: str) -> Path:
        self._check_ref_and_url(branch_name)
        worktrees = self.root / "_repairs"
        try:
            worktrees.mkdir(exist_ok=True)
        except OSError as exc:
            raise WorkspaceError(f"cannot create repair worktree directory: {type(exc).__name__}") from None
        target = worktrees / f"{workspace.repo_key}-{branch_name.replace('/', '-') }"
        if worktrees.resolve() not in target.resolve().parents:
            raise ValueError("repair worktree path escapes the worktrees directory")
        if _exists(target):
            self._remove_tree(target)
        _git("worktree add", "-C", str(workspace.path), "worktree", "add", "-b", branch_name, str(target))
        return target
