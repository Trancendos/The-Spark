import shlex
import sys

from spark.services.validation import run_command


def test_runs_without_a_shell_and_reports_success(tmp_path):
    r = run_command(tmp_path, "t", f"{shlex.quote(sys.executable)} -c \"print('ok')\"")
    assert r.passed and "ok" in r.output


def test_shell_metacharacters_are_not_interpreted(tmp_path):
    marker = tmp_path / "pwned"
    r = run_command(tmp_path, "t", f"{shlex.quote(sys.executable)} -c pass; touch {marker}")
    assert not marker.exists()  # `; touch` was passed as arguments, not run by a shell
    assert r.passed and r.returncode == 0


def test_missing_executable_is_a_failed_result_not_an_exception(tmp_path):
    r = run_command(tmp_path, "t", "definitely-not-a-real-binary --version")
    assert r.passed is False and r.returncode == 127 and "cannot execute" in r.output


def test_scanner_timeout_or_launch_failure_yields_no_findings(monkeypatch, tmp_path):
    import subprocess

    from spark.scanners import command as cmd

    scanner = cmd.JsonCommandScanner.__new__(cmd.JsonCommandScanner)
    monkeypatch.setattr(cmd.JsonCommandScanner, "available", lambda self: True)
    monkeypatch.setattr(cmd.JsonCommandScanner, "command", lambda self, t: ["x"])
    for exc in (subprocess.TimeoutExpired("x", 1), FileNotFoundError("x")):
        def boom(*a, _e=exc, **k):
            raise _e
        monkeypatch.setattr(cmd.subprocess, "run", boom)
        assert scanner.scan(tmp_path) == []


def test_ecosystem_detection_does_not_misclassify(tmp_path):
    from spark.services.ecosystems import detect_ecosystems

    (tmp_path / "package.json").write_text("{}")
    (tmp_path / "yarn.lock").write_text("")
    managers = {e["manager"] for e in detect_ecosystems(tmp_path)}
    assert "npm" not in managers and "yarn" in managers
    plain = tmp_path / "py"
    plain.mkdir()
    (plain / "pyproject.toml").write_text("[project]\nname='x'\n")
    assert detect_ecosystems(plain) == []
    (plain / "pyproject.toml").write_text("[tool.poetry]\nname='x'\n")
    assert [e["manager"] for e in detect_ecosystems(plain)] == ["poetry"]


def test_execute_validation_is_refused_outside_workspace_root(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from spark.api.routes import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    r = TestClient(app).post("/api/validate", json={"path": str(tmp_path), "execute": True})
    assert r.status_code == 403


def test_claim_next_is_exclusive_and_ordered(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from spark.core.db import Base
    from spark.services.scheduler import claim_next, enqueue

    engine = create_engine(f"sqlite:///{tmp_path/'s.db'}")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine)
    with S() as a, S() as b:
        enqueue(a, "scan", priority=10)
        hi = enqueue(a, "scan", priority=90)
        first, second, third = claim_next(a), claim_next(b), claim_next(a)
    assert first.id == hi.id and second.id != hi.id and third is None


def test_default_sqlite_directory_is_created(tmp_path, monkeypatch):
    from spark.core.db import _ensure_sqlite_parent

    _ensure_sqlite_parent(f"sqlite:///{tmp_path}/nested/dir/x.db")
    assert (tmp_path / "nested" / "dir").is_dir()


def test_unbalanced_quote_is_reported_not_raised(tmp_path):
    r = run_command(tmp_path, "t", 'echo "unterminated')
    assert not r.passed and r.returncode == 2 and "cannot parse command" in r.output
