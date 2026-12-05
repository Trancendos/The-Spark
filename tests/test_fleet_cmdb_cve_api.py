import csv

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from spark.api.fleet import router
from spark.fleet.cmdb_audit import audit_workbook
from spark.fleet.cve_watch import KEV_URL, OSV_BATCH, Cache, Component, scan

INV_COLS = ["ServiceID", "Owner", "DeploymentID"]
DEP_COLS = ["DeploymentID", "ServiceID", "Owner"]


def write(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


def audit(tmp_path, inv, dep):
    return audit_workbook(write(tmp_path / "i.csv", INV_COLS, inv), write(tmp_path / "d.csv", DEP_COLS, dep))


def test_clean_workbook_has_no_issues(tmp_path):
    assert audit(tmp_path, [{"ServiceID": "SRV-A", "Owner": "Lilli SC", "DeploymentID": "DEP-A"}],
                 [{"DeploymentID": "DEP-A", "ServiceID": "SRV-A", "Owner": "Lilli SC"}]) == []


def test_every_cmdb_rule_fires(tmp_path):
    inv = [
        {"ServiceID": "SRV-A", "Owner": "Lilli SC", "DeploymentID": "DEP-A"},
        {"ServiceID": "SRV-A", "Owner": "Lilli SC", "DeploymentID": "DEP-A"},   # 001 duplicate
        {"ServiceID": "SRV-B", "Owner": "Lilli SC", "DeploymentID": ""},         # 002 no deployment row
        {"ServiceID": "SRV-C", "Owner": "", "DeploymentID": "DEP-NOPE"},         # 005 blank owner, 006 dangling link
        {"ServiceID": "SRV-D", "Owner": "Unmapped", "DeploymentID": "DEP-A"},    # 008 placeholder, 007 wrong service, 002
    ]
    dep = [
        {"DeploymentID": "DEP-A", "ServiceID": "SRV-A", "Owner": "Lilli SC"},
        {"DeploymentID": "DEP-X", "ServiceID": "SRV-GHOST", "Owner": "x"},       # 003 orphan
        {"DeploymentID": "DEP-Y", "ServiceID": "SRV-A", "Owner": "Someone Else"},  # 004 owner differs
    ]
    got = {(i.code, i.key) for i in audit(tmp_path, inv, dep)}
    assert {("CMDB-001", "SRV-A"), ("CMDB-002", "SRV-B"), ("CMDB-003", "SRV-GHOST"), ("CMDB-004", "SRV-A"),
            ("CMDB-005", "SRV-C"), ("CMDB-006", "SRV-C"), ("CMDB-007", "SRV-D"), ("CMDB-008", "SRV-D")} <= got


def test_unmapped_placeholder_is_a_warning_not_an_error(tmp_path):
    issues = audit(tmp_path, [{"ServiceID": "SRV-A", "Owner": "Unmapped", "DeploymentID": "DEP-A"}],
                   [{"DeploymentID": "DEP-A", "ServiceID": "SRV-A", "Owner": "Unmapped"}])
    assert [(i.code, i.severity) for i in issues] == [("CMDB-008", "warn")]


# ------------------------------------------------------------------ CVE watch
# One fixture drives the stub: advisory -> CVE alias, plus which CVEs CISA lists.
ADVISORIES = {"GHSA-aaaa": "CVE-2024-0001", "GHSA-page2": "CVE-2023-9999"}
KEV_CVES = {"CVE-2024-0001"}
FIRST_PAGE, SECOND_PAGE = "GHSA-aaaa", "GHSA-page2"


def fake_fetch(calls):
    def fetch(method, url, body=None):
        calls.append((method, url))
        if url == OSV_BATCH:
            if body["queries"][0].get("page_token"):
                return {"results": [{"vulns": [{"id": SECOND_PAGE}]}]}
            return {"results": [{"vulns": [{"id": FIRST_PAGE}], "next_page_token": "t"}, {"vulns": []}]}
        if url == KEV_URL:
            return {"vulnerabilities": [{"cveID": c} for c in sorted(KEV_CVES)]}
        for adv, cve in ADVISORIES.items():
            if url.endswith(adv):
                return {"aliases": [cve]}
        raise AssertionError(url)
    return fetch


COMPS = [Component("PyPI", "jinja2", "2.4.1"), Component("PyPI", "clean", "1.0")]


def test_scan_prioritises_kev_and_follows_pagination(tmp_path):
    calls = []
    found = scan(COMPS, fetch=fake_fetch(calls), cache=Cache(tmp_path / "c.json"))
    assert [(f.advisory_id, f.priority, f.kev) for f in found] == [("GHSA-aaaa", "act-now", True), ("GHSA-page2", "scheduled", False)]
    assert all(not f.stale for f in found)


def test_offline_mode_never_touches_network_and_flags_stale(tmp_path):
    cache = Cache(tmp_path / "c.json")
    scan(COMPS, fetch=fake_fetch([]), cache=cache)
    calls = []
    found = scan(COMPS, mode="offline", fetch=fake_fetch(calls), cache=Cache(tmp_path / "c.json"))
    assert calls == [] and found and all(f.stale for f in found)
    assert found[0].kev  # KEV set was cached too


def test_kev_outage_falls_back_to_cached_set(tmp_path):
    cache = Cache(tmp_path / "c.json")
    scan(COMPS, fetch=fake_fetch([]), cache=cache)
    inner = fake_fetch([])

    def flaky(method, url, body=None):
        if url == KEV_URL:
            raise ConnectionError("cisa down")
        return inner(method, url, body)

    found = scan(COMPS, fetch=flaky, cache=Cache(tmp_path / "c.json"))
    assert found[0].priority == "act-now"


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        scan([], mode="telepathy")


# ------------------------------------------------------------------------ API
def make_client():
    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


client = make_client()


def test_api_overview_and_ledger():
    assert client.get("/api/fleet").json()["meta"]["id"] == "CFG-FLEET-001"
    ledger = client.get("/api/fleet/ledger").json()
    assert ledger["ok"] is True and ledger["role_coverage"]["feature_flags"]["live"] == ["FS-FLAG-002"]


def test_api_promotion_check():
    r = client.get("/api/fleet/servers/FS-FLAG-003/promotion", params={"target": "configured"}).json()
    assert r["allowed"] is False
    assert {"cost-unknown", "source-kind:hosted_paid", "licence-not-accepted:Proprietary"} <= set(r["blockers"])
    ok = client.get("/api/fleet/servers/FS-OBS-001/promotion", params={"target": "configured"}).json()
    assert ok["blockers"] == [] and ok["allowed"] is True
    assert client.get("/api/fleet/servers/NOPE/promotion").status_code == 404
    assert client.get("/api/fleet/servers/FS-FLAG-001/promotion", params={"target": "bogus"}).status_code == 422


def test_api_dry_run_cannot_execute():
    body = {
        "signal": {"service": "notifications", "error_rate": 0.3, "samples": 500, "baseline_error_rate": 0.01},
        "changes": [{"flag_key": "new-checkout", "seconds_ago": 30, "changed_by": "ci-bot"}],
        "flags": {"new-checkout": True},
        "autonomy": "propose",
    }
    r = client.post("/api/fleet/remediation/evaluate", json=body).json()
    assert r["dry_run"] is True and r["decisions"][0]["kind"] == "proposal"
    assert client.post("/api/fleet/remediation/evaluate", json={**body, "autonomy": "approved_execute"}).status_code == 422
    assert client.post("/api/fleet/remediation/evaluate", json={**body, "flags": {}}).status_code == 422


def evaluate_body(**signal):
    base = {"service": "notifications", "error_rate": 0.2, "samples": 500, "baseline_error_rate": 0.0}
    return {
        "signal": {**base, **signal},
        "changes": [{"flag_key": "f", "seconds_ago": 30}],
        "flags": {"f": True},
    }


@pytest.mark.parametrize("signal,kind", [
    ({"error_rate": 0.05, "samples": 50}, "proposal"),    # exactly on both thresholds: degraded
    ({"error_rate": 0.0499, "samples": 50}, "healthy"),   # just under the error-rate floor
    ({"error_rate": 0.05, "samples": 49}, "healthy"),     # just under the sample floor
    ({"error_rate": 1.0, "samples": 1_000_000}, "proposal"),
    ({"error_rate": 0.0, "samples": 0}, "healthy"),
])
def test_api_evaluate_threshold_boundaries(signal, kind):
    r = client.post("/api/fleet/remediation/evaluate", json=evaluate_body(**signal))
    assert r.status_code == 200 and r.json()["decisions"][0]["kind"] == kind


@pytest.mark.parametrize("signal", [{"error_rate": 1.01}, {"error_rate": -0.01}, {"samples": -1}, {"baseline_error_rate": 2}])
def test_api_evaluate_rejects_out_of_range_signal(signal):
    assert client.post("/api/fleet/remediation/evaluate", json=evaluate_body(**signal)).status_code == 422


def test_api_evaluate_with_no_changes_reports_uncorrelated_spike():
    body = evaluate_body()
    body["changes"], body["flags"] = [], {}
    assert client.post("/api/fleet/remediation/evaluate", json=body).json()["decisions"][0]["kind"] == "observed"


def test_corrupt_or_unwritable_cache_degrades_instead_of_crashing(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text("{not json")
    found = scan(COMPS, fetch=fake_fetch([]), cache=Cache(bad))
    assert found and found[0].priority == "act-now"
    blocked = tmp_path / "file"
    blocked.write_text("x")
    Cache(blocked / "sub" / "c.json").save()  # parent is a file: OSError swallowed


def test_unreadable_inputs_raise_clear_errors(tmp_path):
    from spark.fleet import cmdb_audit
    from spark.fleet.registry import FleetConfigError, load_fleet

    with pytest.raises(FleetConfigError, match="cannot load fleet registry"):
        load_fleet(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    with pytest.raises(FleetConfigError):
        load_fleet(bad)
    with pytest.raises(ValueError, match="cannot read workbook sheet"):
        audit_workbook(tmp_path / "nope.csv", tmp_path / "nope2.csv")
    assert cmdb_audit.main([str(tmp_path)]) == 2


def test_failed_kev_or_alias_enrichment_marks_findings_stale(tmp_path):
    inner = fake_fetch([])

    def kev_down(method, url, body=None):
        if url == KEV_URL:
            raise ConnectionError("down")
        return inner(method, url, body)

    assert all(f.stale for f in scan(COMPS, fetch=kev_down, cache=Cache(tmp_path / "a.json")))

    def alias_down(method, url, body=None):
        if "/vulns/" in url:
            raise ConnectionError("down")
        return inner(method, url, body)

    assert all(f.stale for f in scan(COMPS, fetch=alias_down, cache=Cache(tmp_path / "b.json")))


def test_api_bounds_dry_run_input_and_maps_broken_registry_to_503(monkeypatch):
    big = evaluate_body()
    big["changes"] = [{"flag_key": "f", "seconds_ago": 1}] * 201
    assert client.post("/api/fleet/remediation/evaluate", json=big).status_code == 422

    from spark.api import fleet as api_fleet
    from spark.fleet.registry import FleetConfigError

    def broken():
        raise FleetConfigError("cannot load fleet registry x.json: OSError")

    monkeypatch.setattr(api_fleet, "load_fleet", broken)
    r = client.get("/api/fleet/ledger")
    assert r.status_code == 503 and "registry unavailable" in r.json()["detail"]


def test_short_osv_answer_is_an_error_not_a_clean_bill(tmp_path):
    inner = fake_fetch([])

    def short(method, url, body=None):
        if url == OSV_BATCH:
            return {"results": [{"vulns": []}]}  # 1 result for 2 queries
        return inner(method, url, body)

    with pytest.raises(RuntimeError, match="OSV returned 1 results for 2 queries"):
        scan(COMPS, fetch=short, cache=Cache(tmp_path / "c.json"))


def test_wrongly_shaped_cache_sections_are_ignored(tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text('{"components": [], "aliases": "x", "kev": {"ids": ["CVE-2024-0001"], "fetched_at": 1}}')
    cache = Cache(bad)
    assert cache.data["components"] == {} and cache.data["aliases"] == {} and cache.data["kev"]["ids"] == ["CVE-2024-0001"]
    assert scan(COMPS, fetch=fake_fetch([]), cache=cache)


def test_api_evaluate_returns_503_when_the_audit_log_is_unavailable(monkeypatch):
    from spark.fleet import remediation as rem

    def boom(self, *a, **k):
        raise rem.AuditLogError("cannot read audit log")

    monkeypatch.setattr(rem.RemediationEngine, "evaluate", boom)
    r = client.post("/api/fleet/remediation/evaluate", json=evaluate_body())
    assert r.status_code == 503 and "audit log unavailable" in r.json()["detail"]
