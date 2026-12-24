from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


def _ensure_sqlite_dir(database_url: str) -> None:
    if database_url.startswith("sqlite:///"):
        raw_path = database_url.replace("sqlite:///", "", 1)
        if raw_path and raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir(settings.DATABASE_URL)

connect_args = (
    {"check_same_thread": False}
    if settings.DATABASE_URL.startswith("sqlite")
    else {}
)

engine: Engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    future=True,
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:
    if settings.DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy 2.0 ORM models."""


def _migrate_sqlite_columns() -> None:
    """Idempotently add newer nullable columns to existing local SQLite databases."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        table_check = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='documents'"
        ).fetchone()
        if not table_check:
            return
        existing_cols = {
            row[1] for row in conn.exec_driver_sql("PRAGMA table_info(documents)").fetchall()
        }
        migrations = [
            ("watched_folder_id", "ALTER TABLE documents ADD COLUMN watched_folder_id INTEGER REFERENCES watched_folders(id) ON DELETE CASCADE"),
            ("source_path", "ALTER TABLE documents ADD COLUMN source_path VARCHAR(1024)"),
            ("source_mtime", "ALTER TABLE documents ADD COLUMN source_mtime FLOAT"),
        ]
        for col_name, ddl in migrations:
            if col_name not in existing_cols:
                conn.exec_driver_sql(ddl)


def init_db() -> None:
    """Create database tables if they do not exist and apply safe column migrations."""
    from app.models import models  # noqa: F401

    _ensure_sqlite_dir(settings.DATABASE_URL)
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
