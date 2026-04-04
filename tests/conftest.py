from typeguard import install_import_hook

install_import_hook(packages=["foreman_expense_bot"])

from typing import TYPE_CHECKING

from unittest.mock import AsyncMock

from dotenv import load_dotenv

load_dotenv(".env.test", override=True)

import pytest
import pytest_asyncio

from aiogram import Bot
from pytest_mock_resources import create_postgres_fixture
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from foreman_expense_bot.config import Settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from sqlalchemy.ext.asyncio import AsyncEngine

# pytest-mock-resources: ephemeral PostgreSQL (function-scoped, fresh DB per test).
# Name "alembic_engine" is required by pytest-alembic convention.
alembic_engine = create_postgres_fixture()


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings()


@pytest_asyncio.fixture
async def engine(alembic_engine, alembic_runner) -> AsyncGenerator[AsyncEngine]:
    """Async engine to the same DB with migrations applied.

    ``alembic_runner`` is provided by the *pytest-alembic* plugin and uses
    ``alembic_engine`` to apply migrations via the sync path.
    """
    alembic_runner.migrate_up_to("head")
    async_url = alembic_engine.url.set(drivername="postgresql+asyncpg")
    eng = create_async_engine(async_url)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession]:
    """Per-test async session. DB is discarded after test — no rollback needed."""
    async with AsyncSession(bind=engine, expire_on_commit=False) as session:
        yield session


@pytest_asyncio.fixture
async def redis_client(pmr_redis_container, pmr_redis_config) -> AsyncGenerator[Redis]:
    """Async Redis client connected to pytest-mock-resources container.

    ``pmr_redis_container`` / ``pmr_redis_config`` are provided by pytest-mock-resources.
    """
    # single_connection_client avoids pool-level event loop issues on teardown
    client: Redis = Redis(
        host=pmr_redis_config.host, port=pmr_redis_config.port, db=0, single_connection_client=True
    )
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.fixture
def bot() -> AsyncMock:
    return AsyncMock(spec=Bot)
