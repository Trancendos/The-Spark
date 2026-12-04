from spark.services.probability import ProbabilityFactors, calculate_probability, focus_band
from spark.services.logic_cores import assess_logic
from spark.services.foresight import calculate_foresight


def test_probability_keeps_observed_exploitation_separate():
    base = ProbabilityFactors(reachability=.7, epss=.5, kev=0, runtime_exposure=.8, repo_criticality=.8, recurrence=.2)
    exploited = ProbabilityFactors(reachability=.7, epss=.5, kev=1, runtime_exposure=.8, repo_criticality=.8, recurrence=.2)
    assert calculate_probability(exploited) > calculate_probability(base)


def test_logic_core_withholds_legitimacy_without_corroboration():
    result = assess_logic(factors=ProbabilityFactors(epss=.8), evidence_strength=.9, independent_sources=1, deterministic_validation=False)
    assert result.legitimate is False
    assert "insufficient-independent-corroboration" in result.caveats


def test_logic_core_can_validate_strong_evidence():
    result = assess_logic(factors=ProbabilityFactors(reachability=1, epss=.8, kev=1), evidence_strength=.95, independent_sources=3, deterministic_validation=True)
    assert result.legitimate is True
    assert result.accuracy >= .9


def test_foresight_exposes_probability_confidence_and_priority_separately():
    f = calculate_foresight(probability=.55, logic_accuracy=.9, impact=.95, trend_strength=.8, horizon_days=180)
    assert f.band == "foresight-target"
    assert f.probability == .55
    assert 0 <= f.confidence <= 1
    assert 0 <= f.score <= 100
