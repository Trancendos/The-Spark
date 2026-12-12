from dataclasses import replace
from datetime import date

import pytest

from spark.fleet.ledger import policy_violations, promotion_blockers, validate
from spark.fleet.registry import Fleet, authorize, load_fleet


def clone(fleet, **changes_by_id):
    servers = {k: (replace(v, **changes_by_id[k]) if k in changes_by_id else v) for k, v in fleet.servers.items()}
    return Fleet(fleet.meta, fleet.policy, fleet.roles, servers)


def codes(report):
    return {(f.code, f.subject) for f in report.findings}


def test_shipped_registry_passes_the_zero_cost_ledger():
    report = validate(load_fleet())
    assert report.ok, [f for f in report.errors]


def test_proprietary_source_available_and_unknown_cost_servers_are_blocked_not_deleted():
    fleet = load_fleet()
    for sid in ("FS-FLAG-003", "FS-ERR-002", "FS-SEC-002"):
        assert sid in fleet.servers  # kept for review, never deleted
        assert policy_violations(fleet.servers[sid])
        assert promotion_blockers(fleet.servers[sid], "configured")
    assert promotion_blockers(fleet.servers["FS-FLAG-003"], "planned") == []


def test_paid_server_cannot_be_configured():
    fleet = clone(load_fleet(), **{"FS-FLAG-003": {"state": "configured"}})
    assert ("E_POLICY", "FS-FLAG-003") in codes(validate(fleet))


def test_connected_requires_primary_licence_evidence():
    fleet = clone(load_fleet(), **{"FS-ERR-001": {"state": "connected"}})
    assert ("E_EVIDENCE", "FS-ERR-001") in codes(validate(fleet))
    assert "licence-evidence-not-primary" in promotion_blockers(fleet.servers["FS-ERR-001"], "connected")


def test_write_enabled_needs_verified():
    fleet = clone(load_fleet(), **{"FS-FLAG-002": {"write_enabled": True}})
    assert ("E_WRITE_UNVERIFIED", "FS-FLAG-002") in codes(validate(fleet))


def test_fallbacks_must_exist_and_be_free():
    fleet = clone(load_fleet(), **{"FS-FLAG-001": {"fallbacks": ("FS-NOPE",)}, "FS-OBS-002": {"fallbacks": ("FS-FLAG-003",)}})
    found = codes(validate(fleet))
    assert ("E_UNKNOWN_FALLBACK", "FS-FLAG-001") in found
    assert ("E_FALLBACK_NOT_FREE", "FS-OBS-002") in found


def test_role_redundancy_is_enforced():
    fleet = load_fleet()
    servers = {k: v for k, v in fleet.servers.items() if k != "FS-FLAG-001"}
    report = validate(Fleet(fleet.meta, fleet.policy, fleet.roles, servers))
    assert ("E_ROLE_REDUNDANCY", "feature_flags") in codes(report)


def test_stale_evidence_warns():
    report = validate(load_fleet(), today=date(2027, 12, 4))
    assert any(f.code == "W_STALE_EVIDENCE" for f in report.findings)


def test_every_server_declares_all_three_modes():
    assert not [f for f in validate(load_fleet()).findings if f.code == "W_MODE_UNDECLARED"]


def test_empty_fleet_reports_missing_coverage_instead_of_crashing():
    real = load_fleet()
    report = validate(Fleet({}, {}, real.roles, {}))
    assert not report.ok
    assert {f.subject for f in report.errors if f.code == "E_ROLE_REDUNDANCY"} == set(real.roles)
    assert all(c["compliant"] == [] and c["live"] == [] for c in report.role_coverage.values())


def test_server_with_no_fallbacks_no_tools_and_no_evidence_is_handled():
    bare = replace(load_fleet().servers["FS-OBS-001"], fallbacks=(), read_tools=(), write_tools=(), modes={})
    fleet = clone(load_fleet(), **{"FS-OBS-001": {"fallbacks": (), "read_tools": (), "write_tools": (), "modes": {}}})
    found = codes(validate(fleet))
    assert ("W_MODE_UNDECLARED", "FS-OBS-001") in found
    assert authorize(replace(bare, state="configured"), "anything", actor_tier=1)[1] == "unknown-tool"


def test_unknown_role_and_unparseable_state_are_rejected():
    fleet = clone(load_fleet(), **{"FS-OBS-001": {"role": "not_a_role"}})
    assert ("E_UNKNOWN_ROLE", "FS-OBS-001") in codes(validate(fleet))
    assert promotion_blockers(load_fleet().servers["FS-OBS-001"], "bogus") == ["unknown-state:bogus"]


@pytest.mark.parametrize("tier,allowed", [(0, True), (1, True), (2, True), (3, True), (4, False), (5, False)])
def test_write_tier_boundary(tier, allowed):
    s = replace(load_fleet().servers["FS-FLAG-002"], write_enabled=True, state="verified")
    assert authorize(s, "set_flag", actor_tier=tier, human_approved=True)[0] is allowed


@pytest.mark.parametrize("tier", [-1, 6])
def test_tier_out_of_range_is_denied(tier):
    s = load_fleet().servers["FS-FLAG-002"]
    assert authorize(s, "get_flag", actor_tier=tier) == (False, "invalid-tier")


def test_authorize_matrix():
    s = load_fleet().servers["FS-FLAG-002"]  # configured, get_flag read / set_flag write
    assert authorize(s, "get_flag", actor_tier=5) == (True, "read-allowed")
    assert authorize(s, "set_flag", actor_tier=2, human_approved=True) == (False, "write-disabled")
    v = replace(s, write_enabled=True, state="verified")
    assert authorize(v, "set_flag", actor_tier=4, human_approved=True) == (False, "tier-too-low-for-write")
    assert authorize(v, "set_flag", actor_tier=3) == (False, "human-approval-required")
    assert authorize(v, "set_flag", actor_tier=3, human_approved=True) == (True, "write-approved")
    assert authorize(replace(v, state="configured"), "set_flag", actor_tier=3, human_approved=True)[1] == "write-requires-verified-server"
    assert authorize(s, "drop_everything", actor_tier=1)[1] == "unknown-tool"
    planned = load_fleet().servers["FS-FLAG-001"]
    assert authorize(planned, "get_flag", actor_tier=1)[1] == "server-not-configured"
    assert authorize(s, "get_flag", actor_tier=9)[1] == "invalid-tier"


def test_malformed_evidence_date_is_reported_not_raised():

    base = load_fleet().servers["FS-OBS-001"]
    fleet = clone(load_fleet(), **{"FS-OBS-001": {"evidence": replace(base.evidence, checked_on="not-a-date")}})
    assert ("E_EVIDENCE_DATE", "FS-OBS-001") in codes(validate(fleet))


def test_ledger_cli_exits_2_on_unreadable_registry(tmp_path):
    from spark.fleet.ledger import main

    assert main(["--config", str(tmp_path / "missing.json")]) == 2


def test_malformed_registry_raises_fleet_config_error(tmp_path):
    import json

    from spark.fleet.registry import FleetConfigError

    for body in ({}, {"servers": [{"id": "X"}]}, {"servers": ["not-an-object"]}):
        path = tmp_path / "f.json"
        path.write_text(json.dumps(body))
        with pytest.raises(FleetConfigError):
            load_fleet(path)


def test_tool_listed_as_read_and_write_is_rejected(tmp_path):
    import json

    from spark.fleet.registry import DEFAULT_PATH

    raw = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
    raw["servers"][0]["read_tools"] = ["set_flag"]
    raw["servers"][0]["write_tools"] = ["set_flag"]
    path = tmp_path / "f.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="both read and write"):
        load_fleet(path)


@pytest.mark.parametrize("tier", [True, False, 1.0, "1", None])
def test_non_integer_tiers_are_denied(tier):
    assert authorize(load_fleet().servers["FS-FLAG-002"], "get_flag", actor_tier=tier) == (False, "invalid-tier")


def test_non_object_top_level_sections_are_a_config_error(tmp_path):
    import json

    from spark.fleet.registry import FleetConfigError

    path = tmp_path / "f.json"
    path.write_text(json.dumps({"servers": [], "roles": []}))
    with pytest.raises(FleetConfigError):
        load_fleet(path)
