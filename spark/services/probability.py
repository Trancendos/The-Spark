from dataclasses import dataclass


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class ProbabilityFactors:
    reachability: float = 0.5
    epss: float = 0.0
    kev: float = 0.0
    runtime_exposure: float = 0.5
    repo_criticality: float = 0.5
    recurrence: float = 0.0


def calculate_probability(factors: ProbabilityFactors) -> float:
    """Likelihood-oriented score. KEV is a strong observed-exploitation signal, not a CVSS replacement."""
    r = clamp01(factors.reachability)
    e = clamp01(factors.epss)
    k = clamp01(factors.kev)
    x = clamp01(factors.runtime_exposure)
    c = clamp01(factors.repo_criticality)
    q = clamp01(factors.recurrence)
    score = 0.22 * r + 0.26 * e + 0.22 * k + 0.14 * x + 0.08 * c + 0.08 * q
    return round(clamp01(score), 4)


def focus_band(probability: float, impact: float) -> str:
    p, i = clamp01(probability), clamp01(impact)
    if p >= 0.70 and i >= 0.70:
        return "urgent"
    if i >= 0.75 and 0.30 <= p < 0.70:
        return "foresight-target"
    if p >= 0.60:
        return "high-likelihood"
    if i >= 0.60:
        return "watch"
    return "routine"
