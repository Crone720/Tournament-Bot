from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import event
from core.config import Settings
from core.dependencies import ServiceContainer
from database.base import Base
from database.models import *


@pytest_asyncio.fixture
async def services() -> AsyncIterator[ServiceContainer]:

    settings = Settings(
        BOT_TOKEN="test-token",
        BOT_OWNER_ID=999999999,
        DATABASE_URL_OVERRIDE="sqlite+aiosqlite:///:memory:",
        GOOGLE_SERVICE_ACCOUNT_FILE="",
        GOOGLE_SPREADSHEET_ID="",
    )
    container = ServiceContainer.build(settings)


    @event.listens_for(container.db.engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with container.db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        yield container
    finally:
        await container.close()


@pytest.fixture
def sample_guild() -> tuple[int, str]:
    return (111111111111111111, "Test Esports Guild")
