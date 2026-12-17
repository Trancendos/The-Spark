"""Default-deny API auth: classification, fail-closed, scopes, limits.

Route inventory: 44 application routes (43 under /api + GET /).
Every one is classified in spark/core/auth.py; unknown /api paths
require admin so a future route cannot ship public by accident.
"""
import pytest
from fastapi.testclient import TestClient

from spark.core.auth import ADMIN, EXECUTE, READ, WRITE, required_scope
from spark.main import app

OPERATOR = "operator-token-for-tests-0123456789abcdef"
WRITER = "writer-token-for-tests-0123456789abcdef00"
READER = "reader-token-for-tests-0123456789abcdef00"


@pytest.fixture()
def secured(monkeypatch):
    """Real auth on: conftest's opt-out removed, tokens configured."""
    monkeypatch.delenv("SPARK_API_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("SPARK_API_TOKEN", OPERATOR)
    monkeypatch.setenv("SPARK_API_WRITE_TOKEN", WRITER)
    monkeypatch.setenv("SPARK_API_READ_TOKEN", READER)
    return TestClient(app, raise_server_exceptions=False)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# --- classification of all 44 routes -------------------------------------

EXPECTED = {
    ("GET", "/"): None,
    ("GET", "/api/health"): None,
    # reads
    ("GET", "/api/estate"): READ, ("GET", "/api/repositories"): READ,
    ("GET", "/api/ecosystems/policy/python"): READ,
    ("GET", "/api/patterns"): READ, ("GET", "/api/kanban"): READ,
    ("GET", "/api/imfy/status"): READ, ("GET", "/api/scanners"): READ,
    ("GET", "/api/tools/catalog"): READ, ("GET", "/api/sboms/7"): READ,
    ("GET", "/api/foresight"): READ, ("GET", "/api/ai-bom"): READ,
    ("GET", "/api/jobs"): READ, ("GET", "/api/avatar/cornelius"): READ,
    ("GET", "/api/avatar/toolchain"): READ,
    ("GET", "/api/turings-hub"): READ,
    ("GET", "/api/turings-hub/identities"): READ,
    ("GET", "/api/turings-hub/providers"): READ,
    ("GET", "/api/turings-hub/providers/openai"): READ,
    ("GET", "/api/fleet"): READ, ("GET", "/api/fleet/ledger"): READ,
    ("GET", "/api/fleet/servers/x/promotion"): READ,
    # writes (state or stateless compute POSTs)
    ("POST", "/api/immunity"): WRITE, ("POST", "/api/ingest/sarif"): WRITE,
    ("POST", "/api/ingest/cyclonedx"): WRITE,
    ("POST", "/api/logic/assess"): WRITE, ("POST", "/api/foresight"): WRITE,
    ("POST", "/api/jobs"): WRITE, ("POST", "/api/avatar/cornelius/plan"): WRITE,
    ("POST", "/api/avatar/sessions"): WRITE,
    ("POST", "/api/avatar/sessions/abc/turn"): WRITE,
    ("POST", "/api/turings-hub/route"): WRITE,
    ("POST", "/api/turings-hub/identities/blueprint"): WRITE,
    ("POST", "/api/turings-hub/translate"): WRITE,
    ("POST", "/api/fleet/remediation/evaluate"): WRITE,
    ("POST", "/api/fleet/guard/scan"): WRITE,
    ("POST", "/api/fleet/guard/tool-definitions"): WRITE,
    # execute (host / external / worker effects)
    ("POST", "/api/validate"): EXECUTE, ("POST", "/api/workspaces"): EXECUTE,
    ("POST", "/api/estate/sync"): EXECUTE,
    ("POST", "/api/estate/sync-github"): EXECUTE,
    ("POST", "/api/jobs/claim"): EXECUTE, ("POST", "/api/imfy/chat"): EXECUTE,
}


def test_all_44_routes_classified():
    assert len(EXPECTED) == 44
    for (method, path), scope in EXPECTED.items():
        assert required_scope(method, path) == scope, (method, path)


def test_unknown_api_route_requires_admin_and_docs_require_read():
    assert required_scope("GET", "/api/brand-new-route") == ADMIN
    assert required_scope("DELETE", "/api/jobs") == ADMIN
    assert required_scope("GET", "/openapi.json") == READ
    assert required_scope("GET", "/docs") == READ


def test_ai_bom_persist_is_a_write_not_a_read():
    assert required_scope("GET", "/api/ai-bom", "persist=true") == WRITE
    assert required_scope("GET", "/api/ai-bom", "persist=false") == READ


# --- enforcement -----------------------------------------------------------

def test_public_routes_stay_public(secured):
    assert secured.get("/api/health").status_code == 200
    assert secured.get("/").status_code == 200


def test_unauthenticated_and_wrong_token_denied(secured):
    r = secured.get("/api/estate")
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"
    assert r.headers["www-authenticate"] == "Bearer"
    assert secured.get("/api/estate", headers=bearer("x" * 40)).status_code == 401
    # Non-Bearer schemes and token-in-query never authenticate.
    assert secured.get("/api/estate",
                       headers={"Authorization": f"Basic {OPERATOR}"}).status_code == 401
    assert secured.get(f"/api/estate?token={OPERATOR}").status_code == 401


def test_read_token_reads_but_cannot_write_or_execute(secured):
    assert secured.get("/api/scanners", headers=bearer(READER)).status_code == 200
    r = secured.post("/api/jobs", json={}, headers=bearer(READER))
    assert r.status_code == 403 and r.json()["code"] == "insufficient_scope"
    r = secured.post("/api/validate", json={"path": ".", "execute": True},
                     headers=bearer(READER))
    assert r.status_code == 403


def test_write_token_cannot_execute(secured):
    r = secured.post("/api/validate", json={"path": ".", "execute": True},
                     headers=bearer(WRITER))
    assert r.status_code == 403
    r = secured.post("/api/workspaces", json={"full_name": "o/r"},
                     headers=bearer(WRITER))
    assert r.status_code == 403


def test_operator_token_reaches_execute_routes(secured):
    # 404 (path does not exist) proves auth passed and the handler ran.
    r = secured.post("/api/validate",
                     json={"path": "/nonexistent-spark-path", "execute": False},
                     headers=bearer(OPERATOR))
    assert r.status_code == 404


def test_fail_closed_when_no_token_configured(monkeypatch):
    monkeypatch.delenv("SPARK_API_AUTH_DISABLED", raising=False)
    client = TestClient(app, raise_server_exceptions=False)
    r = client.get("/api/estate")
    assert r.status_code == 503 and r.json()["code"] == "auth_not_configured"
    assert client.get("/api/health").status_code == 200  # liveness only


def test_short_token_is_misconfiguration_not_accepted(monkeypatch):
    monkeypatch.delenv("SPARK_API_AUTH_DISABLED", raising=False)
    monkeypatch.setenv("SPARK_API_TOKEN", "short")
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/api/estate", headers=bearer("short")).status_code == 503


def test_explicit_local_dev_opt_out_still_works(monkeypatch):
    monkeypatch.setenv("SPARK_API_AUTH_DISABLED", "1")
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/api/scanners").status_code == 200


def test_failed_attempts_are_rate_limited(secured):
    # The limiter is per-process, so earlier tests' failures count too;
    # assert the transition to 429 happens within the budget.
    codes = [secured.get("/api/estate",
                         headers=bearer("y" * 40)).status_code
             for _ in range(35)]
    assert codes[0] == 401
    assert 429 in codes and codes[-1] == 429
    assert codes.count(401) <= 30
