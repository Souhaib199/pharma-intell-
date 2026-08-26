import asyncio

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.session import create_db_engine, create_session_factory

TEST_DATABASE_URL = "postgresql+psycopg://pharma_user:db_pass@localhost:55433/pharma_intelligence"


def test_database_url_is_loaded_and_accepted(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()

    try:
        settings = get_settings()
        url = make_url(settings.database_url)
    finally:
        get_settings.cache_clear()

    assert url.drivername == "postgresql+psycopg"
    assert url.database == "pharma_intelligence"


def test_session_factory_can_be_constructed() -> None:
    engine = create_db_engine(TEST_DATABASE_URL)
    session_factory = create_session_factory(engine)
    session = session_factory()

    try:
        assert isinstance(session, AsyncSession)
    finally:
        asyncio.run(session.close())
        asyncio.run(engine.dispose())


def test_sqlalchemy_metadata_exists() -> None:
    assert target_metadata is Base.metadata
    assert "tenants" in target_metadata.tables
    assert "users" in target_metadata.tables
    assert "roles" in target_metadata.tables
    assert "permissions" in target_metadata.tables
    assert "user_roles" in target_metadata.tables
    assert "role_permissions" in target_metadata.tables
    assert "audit_events" in target_metadata.tables
