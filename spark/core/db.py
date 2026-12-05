from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from spark.core.config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_parent(url: str) -> None:
    """SQLite creates the database file but not its directory; create it so a fresh checkout can start."""
    prefix = "sqlite:///"
    if url.startswith(prefix) and url != prefix + ":memory:":
        Path(url[len(prefix):]).parent.mkdir(parents=True, exist_ok=True)


def configure_sqlite(target: Engine) -> Engine:
    """Make SQLite transactions behave like other databases (SQLAlchemy's documented pysqlite recipe).

    pysqlite's legacy mode does not emit BEGIN before SAVEPOINT or DDL, so releasing a savepoint can commit
    the surrounding transaction early and DDL is never rolled back. Taking control of BEGIN fixes both:
    a failed commit leaves nothing half-written, and a failed migration rolls back its DDL.
    """
    if target.dialect.name != "sqlite":
        return target

    @event.listens_for(target, "connect")
    def _disable_implicit_transactions(dbapi_connection, _record):
        dbapi_connection.isolation_level = None

    @event.listens_for(target, "begin")
    def _begin_explicitly(connection):
        connection.exec_driver_sql("BEGIN")

    return target


_ensure_sqlite_parent(settings.spark_db_url)
connect_args = {"check_same_thread": False} if settings.spark_db_url.startswith("sqlite") else {}
engine = configure_sqlite(create_engine(settings.spark_db_url, connect_args=connect_args))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
