from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

# Ensure repository root is importable regardless of pytest invocation path.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from app.db.database import Base, get_db
from app.main import app
from app.services.search_engine import search_engine
from app.services.seeder import seed_sample_documents


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated SQLite DB, upload dir, and seeded FastAPI TestClient."""
    db_file = tmp_path / "test_doculens.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=test_engine)

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file}")

    # Replace database module globals during lifespan startup.
    import app.db.database as db_module
    import app.main as main_module

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(main_module, "SessionLocal", TestingSessionLocal)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "upload_dir": upload_dir,
            "sample_dir": ROOT_DIR / "sample_docs",
        }

    app.dependency_overrides.clear()
    test_engine.dispose()


@pytest.fixture()
def db_session(tmp_path: Path):
    """Provide a standalone SQLite session for unit tests."""
    db_file = tmp_path / "unit_doculens.db"
    unit_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=unit_engine)
    SessionCls = sessionmaker(bind=unit_engine, expire_on_commit=False)
    session = SessionCls()
    try:
        yield session
    finally:
        session.close()
        unit_engine.dispose()


@pytest.fixture()
def seeded_db(db_session):
    seed_sample_documents(
        db=db_session,
        sample_dir=ROOT_DIR / "sample_docs",
        chunk_size=500,
        chunk_overlap=100,
    )
    search_engine.rebuild_from_db(db_session)
    return db_session
