from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_database_url() -> str:
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL is required for database access.")

    return database_url


def create_db_engine(database_url: str | None = None) -> AsyncEngine:
    url = database_url or get_database_url()
    engine_options: dict[str, object] = {"pool_pre_ping": True}
    if url.startswith(("postgresql://", "postgresql+")):
        settings = get_settings()
        engine_options.update(
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout_seconds,
            pool_recycle=settings.db_pool_recycle_seconds,
        )
    return create_async_engine(
        url,
        **engine_options,
    )


def create_session_factory(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


def get_db_engine() -> AsyncEngine:
    global _engine

    if _engine is None:
        _engine = create_db_engine()

    return _engine


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory

    if _session_factory is None:
        _session_factory = create_session_factory(get_db_engine())

    return _session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with get_async_session_factory()() as session:
        yield session


async def dispose_db_engine() -> None:
    global _engine, _session_factory

    if _engine is not None:
        await _engine.dispose()

    _engine = None
    _session_factory = None
