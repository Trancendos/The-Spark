from dataclasses import dataclass, asdict
from spark.services.probability import ProbabilityFactors, calculate_probability, clamp01


@dataclass(frozen=True)
class LogicResult:
    probability: float
    accuracy: float
    caveats: list[str]
    legitimate: bool

    def as_dict(self):
        return asdict(self)


def assess_logic(*, factors: ProbabilityFactors, evidence_strength: float, independent_sources: int = 1,
                 deterministic_validation: bool = False, contradictory_evidence: bool = False) -> LogicResult:
    caveats: list[str] = []
    evidence = clamp01(evidence_strength)
    source_factor = min(1.0, max(0.0, independent_sources / 3.0))
    deterministic = 1.0 if deterministic_validation else 0.0
    contradiction_penalty = 0.30 if contradictory_evidence else 0.0
    accuracy = 0.50 * evidence + 0.25 * source_factor + 0.25 * deterministic - contradiction_penalty
    accuracy = round(clamp01(accuracy), 4)

    if evidence < 0.60:
        caveats.append("evidence-strength-below-target")
    if independent_sources < 2:
        caveats.append("insufficient-independent-corroboration")
    if not deterministic_validation:
        caveats.append("deterministic-validation-pending")
    if contradictory_evidence:
        caveats.append("contradictory-evidence")

    probability = calculate_probability(factors)
    return LogicResult(probability=probability, accuracy=accuracy, caveats=caveats, legitimate=accuracy >= 0.75 and not contradictory_evidence)
