from spark.services.risk import calculate_risk


def test_risk_increases_with_confidence_and_criticality():
    low = calculate_risk("high", 0.2, 0.2, 0.2)
    high = calculate_risk("high", 1.0, 1.0, 1.0)
    assert high > low
    assert high <= 10
