"""Failure injection for filesystem calls: an inspection error must degrade or raise a typed error, never a raw OSError."""
from pathlib import Path

import pytest

from spark.core import db as dbmod
from spark.core.fsutil import safe_exists, safe_is_file
from spark.services import aibom, avatar_pipeline, ecosystems


def _deny(*_a, **_k):
    raise PermissionError("denied")


def test_safe_helpers_treat_unreadable_as_absent(monkeypatch):
    monkeypatch.setattr(Path, "exists", _deny)
    monkeypatch.setattr(Path, "is_file", _deny)
    assert safe_exists(Path("x")) is False and safe_is_file(Path("x")) is False


def test_ecosystem_detection_survives_unreadable_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "exists", _deny)
    assert ecosystems.detect_ecosystems(tmp_path) == []


def test_aibom_hash_is_omitted_when_file_unreadable(monkeypatch, tmp_path):
    f = tmp_path / "m.gguf"
    f.write_bytes(b"abc")
    assert aibom._sha256(f) is not None
    real_open = Path.open
    monkeypatch.setattr(Path, "open", _deny)
    assert aibom._sha256(f) is None
    monkeypatch.setattr(Path, "open", real_open)
    monkeypatch.setattr(Path, "exists", _deny)
    assert aibom.generate_ai_bom(str(f))["components"][0]["hashes"] == []


def test_avatar_reference_unreadable_reports_no_hash(monkeypatch, tmp_path):
    ref = tmp_path / "assets" / "cornelius"
    ref.mkdir(parents=True)
    (ref / "reference.png").write_bytes(b"png")
    monkeypatch.setattr(Path, "read_bytes", _deny)
    out = avatar_pipeline.cornelius_reference(tmp_path)
    assert out["present"] is True and out["sha256"] is None


def test_database_directory_failure_is_typed(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "mkdir", _deny)
    with pytest.raises(dbmod.DatabaseConfigError):
        dbmod._ensure_sqlite_parent(f"sqlite:///{tmp_path}/sub/x.db")


def test_sqlite_transactions_start_immediate(tmp_path):
    from sqlalchemy import create_engine, event, text

    engine = dbmod.configure_sqlite(create_engine(f"sqlite:///{tmp_path/'t.db'}"))
    seen = []

    @event.listens_for(engine, "before_cursor_execute")
    def _capture(_c, _cur, statement, *_rest):
        seen.append(statement)

    with engine.begin() as conn:
        conn.execute(text("select 1"))
    assert "BEGIN IMMEDIATE" in seen
