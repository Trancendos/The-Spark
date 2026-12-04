from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class ToolCandidate:
    name: str
    source: str
    license_known: bool
    open_source: bool
    local_capable: bool
    maintained: bool
    provenance_known: bool
    privacy_reviewed: bool
    zero_cost_path: bool


def evaluate_candidate(candidate: ToolCandidate) -> dict:
    checks = {
        "license": candidate.license_known,
        "open_source": candidate.open_source,
        "local_capable": candidate.local_capable,
        "maintained": candidate.maintained,
        "provenance": candidate.provenance_known,
        "privacy": candidate.privacy_reviewed,
        "zero_cost": candidate.zero_cost_path,
    }
    score = round(100 * sum(checks.values()) / len(checks))
    blockers = [name for name, ok in checks.items() if not ok]
    # Automatic adapter admission is intentionally stricter than discovery.
    approved = all(checks.values())
    return {"candidate": asdict(candidate), "score": score, "approved": approved, "blockers": blockers}
