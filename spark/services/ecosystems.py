from __future__ import annotations

from spark.core.fsutil import safe_exists

from dataclasses import dataclass, asdict
import os
from pathlib import Path


@dataclass(frozen=True)
class EcosystemSignal:
    ecosystem: str
    manager: str
    evidence: str
    lockfile: str | None = None
    build_command: str | None = None
    test_command: str | None = None


DETECTORS = [
    ("nodejs", "npm", "package.json", ["package-lock.json", "npm-shrinkwrap.json"], "npm ci", "npm test --if-present"),
    ("nodejs", "pnpm", "pnpm-lock.yaml", ["pnpm-lock.yaml"], "pnpm install --frozen-lockfile", "pnpm test --if-present"),
    ("nodejs", "yarn", "yarn.lock", ["yarn.lock"], "yarn install --immutable", "yarn test"),
    ("java", "maven", "pom.xml", [], "mvn -B -ntp verify", "mvn -B -ntp test"),
    ("java", "gradle", "build.gradle", ["gradle.lockfile"], "./gradlew build --no-daemon", "./gradlew test --no-daemon"),
    ("java", "gradle", "build.gradle.kts", ["gradle.lockfile"], "./gradlew build --no-daemon", "./gradlew test --no-daemon"),
    ("python", "pip", "requirements.txt", [], "python -m pip install -r requirements.txt", "pytest -q"),
    ("python", "poetry", "pyproject.toml", ["poetry.lock"], "poetry install --no-interaction", "poetry run pytest -q"),
]


def _gradle_commands(root: Path) -> tuple[str, str]:
    """Use the project's Gradle wrapper when it ships one, otherwise the ``gradle`` on PATH.

    A wrapper is optional in Gradle projects; assuming one made every wrapper-less repository fail validation
    before it ran anything.
    """
    wrapper = root / "gradlew"
    if safe_exists(wrapper):
        launcher = "./gradlew" if os.access(wrapper, os.X_OK) else "sh gradlew"
    else:
        launcher = "gradle"
    return f"{launcher} build --no-daemon", f"{launcher} test --no-daemon"


def detect_ecosystems(repo_path: str | Path) -> list[dict]:
    root = Path(repo_path)
    found: list[EcosystemSignal] = []
    seen: set[tuple[str, str]] = set()
    for ecosystem, manager, marker, lock_candidates, build, test in DETECTORS:
        marker_path = root / marker
        if manager == "npm" and any(safe_exists(root / n) for n in ("yarn.lock", "pnpm-lock.yaml", "pnpm-workspace.yaml")):
            continue  # package.json is shared by npm, yarn and pnpm; do not plan `npm ci` for a yarn/pnpm repo
        if manager == "poetry" and safe_exists(marker_path) and not safe_exists(root / "poetry.lock"):
            try:
                is_poetry = "[tool.poetry]" in marker_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                is_poetry = False  # unreadable marker: do not abort detection of the other ecosystems
            if not is_poetry:
                continue  # a plain PEP 621 pyproject.toml is not a Poetry project
        if safe_exists(marker_path) and (ecosystem, manager) not in seen:
            lock = next((name for name in lock_candidates if safe_exists(root / name)), None)
            if manager == "gradle":
                build, test = _gradle_commands(root)
            found.append(EcosystemSignal(ecosystem, manager, marker, lock, build, test))
            seen.add((ecosystem, manager))
    return [asdict(item) for item in found]
