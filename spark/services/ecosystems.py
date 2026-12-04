from __future__ import annotations

from dataclasses import dataclass, asdict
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
    ("nodejs", "pnpm", "pnpm-workspace.yaml", ["pnpm-lock.yaml"], "pnpm install --frozen-lockfile", "pnpm test --if-present"),
    ("nodejs", "yarn", "yarn.lock", ["yarn.lock"], "yarn install --immutable", "yarn test"),
    ("java", "maven", "pom.xml", [], "mvn -B -ntp verify", "mvn -B -ntp test"),
    ("java", "gradle", "build.gradle", ["gradle.lockfile"], "./gradlew build --no-daemon", "./gradlew test --no-daemon"),
    ("java", "gradle", "build.gradle.kts", ["gradle.lockfile"], "./gradlew build --no-daemon", "./gradlew test --no-daemon"),
    ("python", "pip", "requirements.txt", [], "python -m pip install -r requirements.txt", "pytest -q"),
    ("python", "poetry", "pyproject.toml", ["poetry.lock"], "poetry install --no-interaction", "poetry run pytest -q"),
]


def detect_ecosystems(repo_path: str | Path) -> list[dict]:
    root = Path(repo_path)
    found: list[EcosystemSignal] = []
    seen: set[tuple[str, str]] = set()
    for ecosystem, manager, marker, lock_candidates, build, test in DETECTORS:
        marker_path = root / marker
        if marker_path.exists() and (ecosystem, manager) not in seen:
            lock = next((name for name in lock_candidates if (root / name).exists()), None)
            found.append(EcosystemSignal(ecosystem, manager, marker, lock, build, test))
            seen.add((ecosystem, manager))
    return [asdict(item) for item in found]
