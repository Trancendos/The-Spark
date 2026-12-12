import hashlib


def fingerprint(category: str, root_cause: str) -> str:
    normalized = f"{category.strip().lower()}::{root_cause.strip().lower()}"
    return hashlib.sha256(normalized.encode()).hexdigest()[:24]


def build_immunity_rule(category: str, root_cause: str, repair: str, validation: str, prevention: str) -> dict:
    return {
        "fingerprint": fingerprint(category, root_cause),
        "root_cause": root_cause,
        "repair_strategy": repair,
        "validation_strategy": validation,
        "prevention_strategy": prevention,
        "rule_type": category,
    }
