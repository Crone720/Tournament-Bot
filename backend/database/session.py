from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from core.config import Settings


class DatabaseManager:


    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        url = settings.mysql_async_url
        engine_kwargs: dict[str, object] = {
            "echo": False,
            "future": True,
        }
        if not url.startswith("sqlite"):
            engine_kwargs.update(
                {
                    "pool_pre_ping": True,
                    "pool_recycle": 1800,
                    "pool_size": settings.db_pool_size,
                    "max_overflow": settings.db_max_overflow,
                }
            )
        self._engine: AsyncEngine = create_async_engine(url, **engine_kwargs)
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:

        async with self._session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:

        async with self._session_factory() as session:
            try:
                async with session.begin():
                    yield session
            except Exception:
                await session.rollback()
                raise

    async def ping(self) -> bool:

        async with self._engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            return result.scalar_one() == 1

    async def close(self) -> None:

        await self._engine.dispose()
