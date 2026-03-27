from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from foreman_expense_bot.models import Helper

if TYPE_CHECKING:
    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import AsyncEngine


async def test_db_connection(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT 1"))
    assert result.scalar() == 1


async def test_redis_connection(redis_client: Redis) -> None:
    await redis_client.set("test_key", "test_value")
    value = await redis_client.get("test_key")
    assert value == b"test_value"


async def test_tables_exist(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name"
        )
    )
    tables = {row[0] for row in result.fetchall()}
    assert "projects" in tables
    assert "helpers" in tables
    assert "foremen" not in tables


async def test_db_isolation(db_session: AsyncSession, engine: AsyncEngine) -> None:
    """Each test gets its own ephemeral DB — data does not leak between tests."""
    db_session.add(Helper(telegram_id=999999, display_name="Isolation Test"))
    await db_session.commit()

    stmt = select(Helper).where(Helper.telegram_id == 999999)
    assert await db_session.scalar(stmt) is not None

    # A second, independent session to the same engine sees the committed data
    async with AsyncSession(bind=engine, expire_on_commit=False) as other:
        assert await other.scalar(stmt) is not None


async def test_db_isolation_no_leak(db_session: AsyncSession) -> None:
    """Verify data from test_db_isolation does not exist (separate ephemeral DB)."""
    stmt = select(Helper).where(Helper.telegram_id == 999999)
    assert await db_session.scalar(stmt) is None
