"""Database infrastructure: async engine, session factory, and base class."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# Engines are keyed by event loop because asyncpg connections are
# bound to the loop they were created on. Celery workers create a new
# loop per task via asyncio.run(), so we need a fresh engine per loop.
_engines: dict[int, AsyncEngine] = {}
_session_factories: dict[int, async_sessionmaker[AsyncSession]] = {}


def _current_loop_id() -> int:
    """Get an identifier for the current event loop."""
    try:
        loop = asyncio.get_running_loop()
        return id(loop)
    except RuntimeError:
        return 0


def get_engine() -> AsyncEngine:
    """Get or create the async SQLAlchemy engine for the current loop."""
    loop_id = _current_loop_id()
    engine = _engines.get(loop_id)
    if engine is None:
        settings = get_settings()
        engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_pre_ping=True,
        )
        _engines[loop_id] = engine
    return engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get or create the async session factory for the current loop."""
    loop_id = _current_loop_id()
    factory = _session_factories.get(loop_id)
    if factory is None:
        engine = get_engine()
        factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        _session_factories[loop_id] = factory
    return factory


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session and ensure it is closed afterwards."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session
