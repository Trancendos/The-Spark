import copy
import json
from datetime import date

import pytest

from spark.fleet import zero_cost as zc

TODAY = date(2026, 12, 5)
INV = zc.load_inventory()


def codes(findings):
    return {f.code for f in findings}


def sol(inv, sid):
    return next(s for s in inv["solutions"] if s["id"] == sid)


def snap(**kw):
    base = {"provider": "cloudflare", "resource_type": "dns_zone", "resource_id": "z1", "billable": False,
            "monthly_cost_usd": 0, "observed_on": "2026-12-04"}
    return {**base, **kw}


def test_shipped_inventory_has_no_errors_and_flags_unverified_plans():
    f = zc.validate_inventory(INV, today=TODAY)
    assert not [x for x in f if x.severity == "error"]
    assert {"ZC-005", "ZC-006", "ZC-007"} <= {x.subject.split()[0] for x in f if x.code == "W_COST_UNVERIFIED"}


def test_paid_or_nonzero_solution_is_an_error():
    inv = copy.deepcopy(INV)
    sol(inv, "ZC-001")["cost_status"] = "paid"
    assert "E_PAID_SOLUTION" in codes(zc.validate_inventory(inv, today=TODAY))
    inv = copy.deepcopy(INV)
    sol(inv, "ZC-001")["monthly_cost_usd"] = 8.01
    assert "E_PAID_SOLUTION" in codes(zc.validate_inventory(inv, today=TODAY))


def test_verified_free_needs_zero_and_evidence():
    inv = copy.deepcopy(INV)
    s = sol(inv, "ZC-001")
    s["monthly_cost_usd"] = None
    s["evidence"] = {"grade": "none", "source": "", "checked_on": ""}
    assert {"E_FREE_WITHOUT_ZERO", "E_FREE_WITHOUT_EVIDENCE"} <= codes(zc.validate_inventory(inv, today=TODAY))


def test_free_tier_with_overage_risk_needs_a_cap_or_alert():
    inv = copy.deepcopy(INV)
    s = sol(inv, "ZC-005")
    s.update(cost_status="free-tier-with-overage-risk", in_use=True, hard_cap_available=False, alert_configured=False)
    assert "E_OVERAGE_UNGUARDED" in codes(zc.validate_inventory(inv, today=TODAY))
    s["alert_configured"] = True
    assert "E_OVERAGE_UNGUARDED" not in codes(zc.validate_inventory(inv, today=TODAY))


def test_missing_fields_bad_status_duplicates_and_stale_evidence():
    inv = copy.deepcopy(INV)
    inv["solutions"][0]["fallback"] = ""
    inv["solutions"][1]["cost_status"] = "cheap"
    inv["solutions"][2]["id"] = inv["solutions"][3]["id"]
    got = codes(zc.validate_inventory(inv, today=TODAY))
    assert {"E_MISSING_FIELD", "E_BAD_STATUS", "E_DUPLICATE_ID"} <= got
    assert "W_STALE_EVIDENCE" in codes(zc.validate_inventory(INV, today=date(2027, 12, 5)))


def test_snapshot_flags_billable_unexpected_untracked_and_unknown():
    s = [
        snap(),                                                   # fine: expected type, free
        snap(resource_type="r2_bucket", resource_id="b1"),        # not an expected type
        snap(resource_id="z2", billable=True, monthly_cost_usd=5),  # billable
        snap(provider="mystery", resource_id="m1"),               # untracked provider
        snap(resource_id="z3", billable=None, monthly_cost_usd=None),  # unknown
        snap(resource_id="z4", observed_on="2026-01-01"),         # stale
    ]
    got = zc.evaluate_snapshot(INV, s, today=TODAY)
    assert {"E_UNEXPECTED_RESOURCE", "E_BILLABLE_RESOURCE", "E_UNTRACKED_PROVIDER", "W_BILLING_UNKNOWN", "W_STALE_SNAPSHOT"} <= codes(got)
    assert not [f for f in got if f.subject == "cloudflare/dns_zone/z1"]


def test_clean_snapshot_passes():
    assert zc.evaluate_snapshot(INV, [snap()], today=TODAY) == []


def test_unreadable_inputs_are_typed_errors(tmp_path):
    with pytest.raises(zc.ZeroCostConfigError):
        zc.load_inventory(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(zc.ZeroCostConfigError):
        zc.load_inventory(bad)
    bad.write_bytes(b"\xff\xfe")
    with pytest.raises(zc.ZeroCostConfigError):
        zc.load_snapshot(bad)
    bad.write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(zc.ZeroCostConfigError):
        zc.load_snapshot(bad)
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(zc.ZeroCostConfigError):
        zc.load_inventory(bad)


def test_cli_exit_codes(tmp_path, capsys):
    assert zc.main([]) == 0
    assert zc.main(["--strict"]) == 1  # warnings count as errors
    good = tmp_path / "s.json"
    good.write_text(json.dumps([snap(observed_on=date.today().isoformat())]), encoding="utf-8")
    assert zc.main(["--snapshot", str(good)]) == 0
    billable = tmp_path / "b.json"
    billable.write_text(json.dumps([snap(billable=True, monthly_cost_usd=3, observed_on=date.today().isoformat())]), encoding="utf-8")
    assert zc.main(["--snapshot", str(billable)]) == 1
    assert zc.main(["--snapshot", str(tmp_path / "nope.json")]) == 2
    assert "BILLABLE" in capsys.readouterr().out
