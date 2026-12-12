from spark.services.immunity import build_immunity_rule


def test_immunity_fingerprint_is_stable():
    a = build_immunity_rule("dependency", "Pinned vulnerable lib", "upgrade", "tests", "renovate")
    b = build_immunity_rule("dependency", "Pinned vulnerable lib", "upgrade", "tests", "renovate")
    assert a["fingerprint"] == b["fingerprint"]
