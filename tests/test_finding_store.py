import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from spark.core.db import Base, configure_sqlite
from spark.core.migrations import run_migrations
from spark.models.entities import ArchivedFinding, Finding, Repository
from spark.services.finding_store import store_findings
from spark.services.ingestion import parse_sarif


def _doc(*results, tool="Semgrep", artifacts=None):
    run = {"tool": {"driver": {"name": tool}}, "results": list(results)}
    if artifacts:
        run["artifacts"] = artifacts
    return {"runs": [run]}


def _result(line=None, uri="app.py", rule="r1", msg="bad", snippet=None, partial=None, **extra):
    region = {}
    if line is not None:
        region["startLine"] = line
    if snippet is not None:
        region["snippet"] = {"text": snippet}
    res = {"ruleId": rule, "level": "error", "message": {"text": msg},
           "locations": [{"physicalLocation": {"artifactLocation": {"uri": uri}, "region": region}}]}
    if partial:
        res["partialFingerprints"] = partial
    res.update(extra)
    return res


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    run_migrations(engine)
    session = sessionmaker(bind=engine)()
    session.add(Repository(full_name="o/r"))
    session.commit()
    yield session
    session.close()


def test_two_findings_same_rule_different_lines_are_distinct():
    a, b = parse_sarif(_doc(_result(line=10), _result(line=40)))
    assert a.fingerprint != b.fingerprint


def test_identical_results_in_one_document_both_survive_and_are_stable():
    first = parse_sarif(_doc(_result(), _result()))
    again = parse_sarif(_doc(_result(), _result()))
    assert len({f.fingerprint for f in first}) == 2
    assert [f.fingerprint for f in first] == [f.fingerprint for f in again]


def test_scanner_fingerprint_survives_line_move():
    a = parse_sarif(_doc(_result(line=10, partial={"h": "abc"})))[0]
    b = parse_sarif(_doc(_result(line=99, partial={"h": "abc"})))[0]
    assert a.fingerprint == b.fingerprint and a.anchor_kind == "scanner"


def test_snippet_survives_line_move_and_whitespace_change():
    a = parse_sarif(_doc(_result(line=10, snippet="eval(x)")))[0]
    b = parse_sarif(_doc(_result(line=55, snippet="  eval(x)\n")))[0]
    assert a.fingerprint == b.fingerprint and a.anchor_kind == "snippet"


def test_artifact_index_is_resolved():
    res = _result()
    res["locations"][0]["physicalLocation"]["artifactLocation"] = {"index": 0}
    f = parse_sarif(_doc(res, artifacts=[{"location": {"uri": "lib/x.py"}}]))[0]
    other = parse_sarif(_doc(_result(uri="lib/x.py")))[0]
    assert f.base_key == other.base_key


def test_reingest_same_document_is_idempotent(db):
    doc = _doc(_result(line=10), _result(line=40))
    first = store_findings(db, 1, parse_sarif(doc))
    second = store_findings(db, 1, parse_sarif(doc))
    assert (first.imported, second.imported, second.duplicates) == (2, 0, 2)
    assert db.query(Finding).count() == 2


def test_moved_line_anchored_finding_is_followed_not_duplicated(db):
    store_findings(db, 1, parse_sarif(_doc(_result(line=10), _result(line=14))))
    result = store_findings(db, 1, parse_sarif(_doc(_result(line=12), _result(line=16))))  # both drifted by 2
    assert (result.imported, result.moved) == (0, 2)
    rows = db.query(Finding).order_by(Finding.line).all()
    assert [r.line for r in rows] == [12, 16] and all(r.seen_count == 2 for r in rows)


def test_far_move_is_a_new_finding(db):
    store_findings(db, 1, parse_sarif(_doc(_result(line=10))))
    result = store_findings(db, 1, parse_sarif(_doc(_result(line=500))))
    assert (result.imported, result.moved) == (1, 0)


def test_database_rejects_duplicate_fingerprint(db):
    from sqlalchemy.exc import IntegrityError

    db.add(Finding(repository_id=1, fingerprint="x", source="s", category="c", title="t", severity="low"))
    db.commit()
    db.add(Finding(repository_id=1, fingerprint="x", source="s", category="c", title="t", severity="low"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_lost_insert_race_counts_as_duplicate(db, monkeypatch):
    """Simulate another writer inserting between our lookup and our insert."""
    sf = parse_sarif(_doc(_result(line=10)))[0]
    real_query = db.query

    def racing_query(*a, **k):
        q = real_query(*a, **k)
        if a and a[0] is Finding and not getattr(racing_query, "done", False):
            racing_query.done = True
            other = sessionmaker(bind=db.get_bind())()
            other.add(Finding(repository_id=1, fingerprint=sf.fingerprint, source="s", category="c", title="t", severity="low"))
            other.commit()
            other.close()
        return q

    monkeypatch.setattr(db, "query", racing_query)
    result = store_findings(db, 1, [sf])
    assert (result.imported, result.duplicates) == (0, 1)


def test_migration_upgrades_old_schema_and_archives_duplicates(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE repositories (id INTEGER PRIMARY KEY, full_name VARCHAR(255))"))
        c.execute(text("CREATE TABLE findings (id INTEGER PRIMARY KEY, repository_id INTEGER, fingerprint VARCHAR(255), source VARCHAR(80), category VARCHAR(80), title VARCHAR(255), severity VARCHAR(32), confidence FLOAT, risk_score FLOAT, status VARCHAR(40), evidence TEXT, created_at DATETIME)"))
        c.execute(text("CREATE TABLE work_items (id INTEGER PRIMARY KEY, finding_id INTEGER)"))
        for i in (1, 2, 3):
            c.execute(text("INSERT INTO findings VALUES (:i, 1, 'dup', 's', 'c', 't', 'low', 0.5, 0, 'open', '', '2026-01-01')"), {"i": i})
        c.execute(text("INSERT INTO work_items VALUES (1, 3)"))
    Base.metadata.create_all(engine)  # creates the new archive table beside the old findings table
    assert run_migrations(engine) == [1, 2]
    assert run_migrations(engine) == []  # idempotent
    session = sessionmaker(bind=engine)()
    assert session.query(Finding).count() == 1
    assert session.query(ArchivedFinding).count() == 2  # nothing silently lost
    with engine.connect() as c:
        assert c.execute(text("SELECT finding_id FROM work_items")).scalar_one() == 1  # re-pointed, not orphaned
        rows = c.execute(text("SELECT row_json FROM archived_findings")).scalars().all()
    import json as _json
    kept = [_json.loads(r) for r in rows]
    assert all({"confidence", "risk_score", "created_at"} <= set(k) and k["confidence"] == 0.5 for k in kept)  # scores survive archiving


def test_failed_migration_is_not_recorded_and_rerun_completes(monkeypatch):
    from spark.core import migrations

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    calls = {"n": 0}

    def flaky(conn):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")

    monkeypatch.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS + [(99, "flaky", flaky)])
    with pytest.raises(RuntimeError):
        migrations.run_migrations(engine)
    with engine.connect() as c:
        assert 99 not in [r[0] for r in c.execute(text("SELECT version FROM schema_migrations"))]
    assert migrations.run_migrations(engine) == [99]  # earlier migrations stay recorded; only the failed one reruns


@pytest.mark.parametrize("doc", [
    {"runs": "x"}, {"runs": ["x"]}, {"runs": [{"results": ["x"]}]},
    {"runs": [{"results": [{"locations": ["x"]}]}]}, {"runs": [{"results": [{"message": "oops"}]}]},
    {"runs": [{"results": [{"locations": [{"physicalLocation": {"region": "x"}}]}]}]},
])
def test_malformed_sarif_is_rejected_with_a_clear_error(doc):
    from spark.services.ingestion import MalformedSarif

    with pytest.raises(MalformedSarif):
        parse_sarif(doc)


def test_malformed_sarif_returns_422_not_500():
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from spark.core.db import get_db
    from spark.main import app

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    run_migrations(engine)
    maker = sessionmaker(bind=engine)
    with maker() as s:
        s.add(Repository(full_name="o/r"))
        s.commit()

    def override():
        d = maker()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_db] = override
    try:
        r = TestClient(app).post("/api/ingest/sarif", json={"repository_id": 1, "document": {"runs": [{"results": ["x"]}]}})
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 422 and "results[0]" in r.json()["detail"]


@pytest.mark.parametrize("doc", [{"components": "x"}, {"components": ["x"]}, {"components": [{"name": "a", "licenses": [5]}]}])
def test_malformed_cyclonedx_is_rejected(doc):
    from spark.services.ingestion import MalformedSarif, parse_cyclonedx

    with pytest.raises(MalformedSarif):
        parse_cyclonedx(doc)


def test_database_failure_at_commit_rolls_back_and_route_returns_503(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.pool import StaticPool

    from spark.core.db import get_db
    from spark.main import app

    engine = configure_sqlite(create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool))
    Base.metadata.create_all(engine)
    run_migrations(engine)
    maker = sessionmaker(bind=engine)
    with maker() as s:
        s.add(Repository(full_name="o/r"))
        s.commit()
    sessions = []

    def override():
        d = maker()
        sessions.append(d)
        try:
            yield d
        finally:
            d.close()

    def failing_commit(self):
        raise OperationalError("COMMIT", {}, Exception("disk I/O error /secret/path"))

    app.dependency_overrides[get_db] = override
    try:
        monkeypatch.setattr("sqlalchemy.orm.Session.commit", failing_commit)
        r = TestClient(app).post("/api/ingest/sarif", json={"repository_id": 1, "document": _doc(_result(line=3))})
    finally:
        app.dependency_overrides.pop(get_db, None)
        monkeypatch.undo()
    assert r.status_code == 503 and "secret/path" not in r.text
    with maker() as check:
        assert check.query(Finding).count() == 0  # nothing half-written


def test_configured_sqlite_rolls_back_failed_ddl_too():
    engine = configure_sqlite(create_engine("sqlite://"))
    with pytest.raises(RuntimeError):
        with engine.begin() as c:
            c.execute(text("CREATE TABLE half_done (x INTEGER)"))
            raise RuntimeError("fail")
    with engine.connect() as c:
        from sqlalchemy import inspect

        assert not inspect(c).has_table("half_done")


def test_lost_race_on_a_moved_finding_does_not_fail_the_request(db, monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    store_findings(db, 1, parse_sarif(_doc(_result(line=10))))
    real_flush = Session.flush
    state = {"raised": False}

    def flaky_flush(self, *a, **k):
        if not state["raised"] and self.in_nested_transaction():
            state["raised"] = True
            raise IntegrityError("x", {}, Exception("unique"))
        return real_flush(self, *a, **k)

    monkeypatch.setattr(Session, "flush", flaky_flush)
    result = store_findings(db, 1, parse_sarif(_doc(_result(line=12))))
    assert state["raised"] and result.moved == 0
    assert result.imported + result.duplicates >= 1  # handled as new or duplicate, not an exception


def test_seen_count_is_incremented_in_the_database(db):
    store_findings(db, 1, parse_sarif(_doc(_result(line=10))))
    store_findings(db, 1, parse_sarif(_doc(_result(line=10))))
    store_findings(db, 1, parse_sarif(_doc(_result(line=10))))
    assert db.query(Finding).one().seen_count == 3


def test_prepare_workspace_releases_the_database_transaction_before_git_work(tmp_path, monkeypatch):
    """BEGIN IMMEDIATE holds SQLite's write lock for the whole transaction, so the read must end before a slow clone."""
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from spark.api import routes
    from spark.core.db import get_db
    from spark.main import app

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    run_migrations(engine)
    maker = sessionmaker(bind=engine)
    with maker() as s:
        s.add(Repository(full_name="o/r", clone_url="https://example.com/o/r.git"))
        s.commit()
    seen = {}
    session = maker()

    def override():
        yield session

    class FakeManager:
        def clone_or_refresh(self, full_name, clone_url, branch):
            seen["in_transaction"] = session.in_transaction()
            seen["args"] = (full_name, clone_url, branch)
            return type("WS", (), {"path": tmp_path})()

    monkeypatch.setattr(routes, "WorkspaceManager", FakeManager)
    app.dependency_overrides[get_db] = override
    try:
        r = TestClient(app).post("/api/workspaces", json={"full_name": "o/r"})
    finally:
        app.dependency_overrides.pop(get_db, None)
        session.close()
    assert r.status_code == 200, r.text
    assert seen["in_transaction"] is False
    assert seen["args"] == ("o/r", "https://example.com/o/r.git", "main")


def test_workspace_requests_for_one_repository_are_serialised_but_different_ones_are_not():
    from spark.api import routes

    assert routes._workspace_lock("o/r") is routes._workspace_lock("o/r")
    assert routes._workspace_lock("o/r") is not routes._workspace_lock("o/other")


def test_blueprint_endpoint_rejects_unknown_autonomy_with_422_not_500():
    from fastapi.testclient import TestClient

    from spark.main import app

    body = {"id": "a", "display_name": "A", "role": "r"}
    client = TestClient(app)
    assert client.post("/api/turings-hub/identities/blueprint", json={**body, "autonomy": "root"}).status_code == 422
    assert client.post("/api/turings-hub/identities/blueprint", json={**body, "provider_policy": "anything"}).status_code == 422
    ok = client.post("/api/turings-hub/identities/blueprint", json={**body, "autonomy": "observe"})
    assert ok.status_code == 200 and ok.json()["autonomy"] == "observe"
