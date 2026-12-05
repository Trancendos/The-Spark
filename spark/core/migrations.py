"""Versioned, idempotent schema migrations (SVC-CORE-MIG-001).

``Base.metadata.create_all`` creates missing tables but never alters an existing one, so a database created
by an earlier release would silently miss new columns and unique indexes. This runner closes that gap with
no third-party dependency: each migration has a number, runs once inside a transaction, and is recorded in
``schema_migrations``. Alembic (MIT) is the drop-in alternative if the schema outgrows this.

Failure model: a migration is recorded only after it finishes. On PostgreSQL its changes roll back with the
transaction. On SQLite that holds for engines set up with ``spark.core.db.configure_sqlite`` (the application
engine); on a plain pysqlite engine DDL is not transactional, so a failed migration can leave earlier DDL in
place. Every migration is therefore written to be
re-runnable (guarded ADD COLUMN, CREATE ... IF NOT EXISTS, duplicate handling keyed on current state), and a
failed one is simply retried on the next start.

Migrations never delete data outright: rows removed to satisfy a new constraint are copied to an archive
table first, and every migration logs what it did.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Callable

from sqlalchemy import Connection, Engine, inspect, text

log = logging.getLogger("spark.migrations")


def _columns(conn: Connection, table: str) -> set[str]:
    return {c["name"] for c in inspect(conn).get_columns(table)}


def _has_table(conn: Connection, table: str) -> bool:
    return inspect(conn).has_table(table)


def _add_column(conn: Connection, table: str, column: str, ddl: str) -> None:
    if column not in _columns(conn, table):
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        log.info("added %s.%s", table, column)


def m001_finding_identity_and_uniqueness(conn: Connection) -> None:
    """Add drift-tolerant identity columns to findings, merge existing duplicates, then enforce uniqueness."""
    if not _has_table(conn, "findings"):
        return
    _add_column(conn, "findings", "base_key", "VARCHAR(64) NOT NULL DEFAULT ''")
    _add_column(conn, "findings", "line", "INTEGER")
    _add_column(conn, "findings", "anchor_kind", "VARCHAR(16) NOT NULL DEFAULT 'none'")
    _add_column(conn, "findings", "last_seen_at", "TIMESTAMP")
    _add_column(conn, "findings", "seen_count", "INTEGER NOT NULL DEFAULT 1")

    if _has_table(conn, "archived_findings"):
        now = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
        dupes = conn.execute(text(
            "SELECT f.id, k.keep_id FROM findings f "
            "JOIN (SELECT repository_id, fingerprint, MIN(id) AS keep_id FROM findings GROUP BY repository_id, fingerprint HAVING COUNT(*) > 1) k "
            "ON f.repository_id = k.repository_id AND f.fingerprint = k.fingerprint AND f.id <> k.keep_id"
        )).all()
        _add_column(conn, "archived_findings", "row_json", "TEXT NOT NULL DEFAULT ''")
        for dup_id, keep_id in dupes:
            # Keep every column of the row being removed (confidence, risk score, line, counters), not just the headline fields.
            full_row = conn.execute(text("SELECT * FROM findings WHERE id = :dup"), {"dup": dup_id}).mappings().one()
            conn.execute(text(
                "INSERT INTO archived_findings (original_id, kept_id, reason, repository_id, fingerprint, source, category, title, severity, status, evidence, original_created_at, row_json, archived_at) "
                "SELECT id, :keep, 'duplicate-fingerprint', repository_id, fingerprint, source, category, title, severity, status, evidence, created_at, :row_json, :now FROM findings WHERE id = :dup"
            ), {"keep": keep_id, "dup": dup_id, "now": now, "row_json": json.dumps(dict(full_row), default=str, sort_keys=True)})
            # Re-point anything that referenced the duplicate so no work item or assessment is orphaned.
            for table in ("work_items", "logic_assessments"):
                if _has_table(conn, table):
                    conn.execute(text(f"UPDATE {table} SET finding_id = :keep WHERE finding_id = :dup"), {"keep": keep_id, "dup": dup_id})
            conn.execute(text("DELETE FROM findings WHERE id = :dup"), {"dup": dup_id})
        if dupes:
            log.warning("archived %d duplicate findings into archived_findings", len(dupes))

    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_findings_repo_fingerprint ON findings (repository_id, fingerprint)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_findings_repo_base_key ON findings (repository_id, base_key)"))


def m002_sbom_uniqueness(conn: Connection) -> None:
    """One SBOM per (repository, content hash). Duplicate documents keep the oldest; components move to it."""
    if not _has_table(conn, "sbom_documents"):
        return
    dupes = conn.execute(text(
        "SELECT d.id, k.keep_id FROM sbom_documents d "
        "JOIN (SELECT repository_id, content_hash, MIN(id) AS keep_id FROM sbom_documents GROUP BY repository_id, content_hash HAVING COUNT(*) > 1) k "
        "ON d.repository_id = k.repository_id AND d.content_hash = k.content_hash AND d.id <> k.keep_id"
    )).all()
    if dupes:
        # Identical content_hash means identical components, so the duplicates' components are redundant copies.
        # They are archived as JSON before removal.
        conn.execute(text("CREATE TABLE IF NOT EXISTS archived_sbom_documents (original_id INTEGER, kept_id INTEGER, repository_id INTEGER, content_hash VARCHAR(128), raw_json TEXT, archived_at TIMESTAMP)"))
        now = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
        for dup_id, keep_id in dupes:
            conn.execute(text("INSERT INTO archived_sbom_documents SELECT id, :keep, repository_id, content_hash, raw_json, :now FROM sbom_documents WHERE id = :dup"), {"keep": keep_id, "dup": dup_id, "now": now})
            if _has_table(conn, "sbom_components"):
                conn.execute(text("DELETE FROM sbom_components WHERE sbom_id = :dup"), {"dup": dup_id})
            conn.execute(text("DELETE FROM sbom_documents WHERE id = :dup"), {"dup": dup_id})
        log.warning("archived %d duplicate SBOM documents into archived_sbom_documents", len(dupes))
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_sbom_repo_content_hash ON sbom_documents (repository_id, content_hash)"))


MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (1, "finding identity columns and uniqueness", m001_finding_identity_and_uniqueness),
    (2, "sbom uniqueness", m002_sbom_uniqueness),
]


def run_migrations(engine: Engine) -> list[int]:
    """Apply pending migrations in order; return the versions applied this call. Safe to call on every start."""
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name VARCHAR(200) NOT NULL, applied_at TIMESTAMP NOT NULL)"))
    applied: list[int] = []
    for version, name, fn in MIGRATIONS:
        with engine.begin() as conn:  # one transaction per migration; see the failure model in the module docstring
            done = conn.execute(text("SELECT 1 FROM schema_migrations WHERE version = :v"), {"v": version}).first()
            if done:
                continue
            try:
                fn(conn)
            except Exception:
                # Fail fast: serving requests on a half-migrated schema is worse than refusing to start.
                log.exception("migration %03d %s failed; it will be retried on the next start", version, name)
                raise
            conn.execute(text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, :t)"),
                         {"v": version, "n": name, "t": datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")})
            applied.append(version)
            log.info("applied migration %03d %s", version, name)
    return applied
