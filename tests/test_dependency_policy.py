from spark.services.dependency_policy import policy_for


def test_node_policy_requires_lockfile_and_cooldown():
    policy = policy_for("npm")
    assert policy["lockfile_required"] is True
    assert policy["minimum_release_age_days"] >= 7
    assert policy["require_validation"] is True


def test_gradle_policy_has_supply_chain_controls():
    policy = policy_for("gradle")
    assert "dependency-verification" in policy["supply_chain_checks"]
