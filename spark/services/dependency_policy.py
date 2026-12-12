from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class DependencyPolicy:
    ecosystem: str
    lockfile_required: bool
    minimum_release_age_days: int
    allowed_update_types: tuple[str, ...]
    require_validation: bool
    require_human_approval_for_major: bool
    supply_chain_checks: tuple[str, ...]


POLICIES = {
    "nodejs": DependencyPolicy(
        "nodejs", True, 7, ("patch", "minor", "major"), True, True,
        ("lockfile", "npm-audit", "osv", "sbom", "provenance-when-published"),
    ),
    "maven": DependencyPolicy(
        "maven", False, 7, ("patch", "minor", "major"), True, True,
        ("dependency-tree", "osv", "sbom", "strict-checksum-where-supported"),
    ),
    "gradle": DependencyPolicy(
        "gradle", True, 7, ("patch", "minor", "major"), True, True,
        ("dependency-locking", "dependency-verification", "osv", "sbom"),
    ),
}


def policy_for(ecosystem_or_manager: str) -> dict:
    key = ecosystem_or_manager.lower()
    if key in ("npm", "pnpm", "yarn"):
        key = "nodejs"
    return asdict(POLICIES.get(key, DependencyPolicy(key, False, 7, ("patch", "minor"), True, True, ("osv", "sbom"))))
