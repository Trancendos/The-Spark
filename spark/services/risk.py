SEVERITY = {"critical": 10.0, "high": 8.0, "medium": 5.0, "low": 2.0, "info": 0.5}


def calculate_risk(severity: str, confidence: float = 0.5, exposure: float = 0.5, criticality: float = 0.5) -> float:
    base = SEVERITY.get(severity.lower(), 1.0)
    modifier = 0.35 * confidence + 0.30 * exposure + 0.35 * criticality
    return round(min(10.0, base * (0.7 + modifier)), 2)
