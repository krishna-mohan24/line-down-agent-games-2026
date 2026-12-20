"""Async SQLAlchemy engine and session factory."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from ag_common.settings import DbSettings


def create_engine(settings: DbSettings | None = None) -> AsyncEngine:
    settings = settings or DbSettings()
    return create_async_engine(
        settings.async_url,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,  # Cloud SQL closes idle connections; reconnect transparently
        pool_recycle=1800,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
