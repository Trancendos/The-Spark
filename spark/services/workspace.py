from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import shutil
import subprocess

from spark.core.config import settings


@dataclass(frozen=True)
class Workspace:
    repo_key: str
    path: Path


class WorkspaceManager:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or settings.workspace_root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _key(self, full_name: str) -> str:
        digest = hashlib.sha256(full_name.encode()).hexdigest()[:10]
        return f"{full_name.replace('/', '__')}-{digest}"

    def clone_or_refresh(self, full_name: str, clone_url: str, branch: str = "main") -> Workspace:
        key = self._key(full_name)
        path = self.root / key
        if path.exists() and (path / ".git").exists():
            subprocess.run(["git", "-C", str(path), "fetch", "--all", "--prune"], check=True, capture_output=True, text=True)
            subprocess.run(["git", "-C", str(path), "checkout", branch], check=True, capture_output=True, text=True)
            subprocess.run(["git", "-C", str(path), "reset", "--hard", f"origin/{branch}"], check=True, capture_output=True, text=True)
        else:
            if path.exists():
                shutil.rmtree(path)
            subprocess.run(["git", "clone", "--depth", "1", "--branch", branch, clone_url, str(path)], check=True, capture_output=True, text=True)
        return Workspace(key, path)

    def create_repair_worktree(self, workspace: Workspace, branch_name: str) -> Path:
        worktrees = self.root / "_repairs"
        worktrees.mkdir(exist_ok=True)
        target = worktrees / f"{workspace.repo_key}-{branch_name.replace('/', '-') }"
        if target.exists():
            shutil.rmtree(target)
        subprocess.run(
            ["git", "-C", str(workspace.path), "worktree", "add", "-b", branch_name, str(target)],
            check=True,
            capture_output=True,
            text=True,
        )
        return target
