from dataclasses import dataclass, asdict
from spark.services.probability import clamp01, focus_band


@dataclass(frozen=True)
class ForesightResult:
    probability: float
    confidence: float
    impact: float
    horizon_days: int
    score: float
    band: str

    def as_dict(self):
        return asdict(self)


def calculate_foresight(*, probability: float, logic_accuracy: float, impact: float, trend_strength: float,
                        horizon_days: int = 90) -> ForesightResult:
    p, a, i, t = map(clamp01, (probability, logic_accuracy, impact, trend_strength))
    confidence = round(clamp01(0.70 * a + 0.30 * t), 4)
    # Separate likelihood, evidence confidence and impact. Score is prioritisation, not certainty.
    score = round(100.0 * p * i * (0.60 + 0.40 * confidence), 2)
    return ForesightResult(p, confidence, i, max(1, int(horizon_days)), score, focus_band(p, i))
