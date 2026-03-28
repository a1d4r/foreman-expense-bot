from typing import TYPE_CHECKING

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import NoResultFound

from foreman_expense_bot.models.helper import Helper

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from foreman_expense_bot.types import HelperId, TelegramId


async def add_helper(
    session: AsyncSession,
    *,
    telegram_id: TelegramId,
    username: str | None = None,
    display_name: str | None = None,
) -> Helper:
    """Add a new helper or reactivate a previously revoked one.

    If a helper with the given ``telegram_id`` was revoked earlier, the record
    is reactivated (``revoked_at`` cleared, ``username``/``display_name``
    updated).  Attempting to add a duplicate *active* helper lets the database
    ``UNIQUE`` constraint raise ``IntegrityError``.
    """
    stmt = select(Helper).where(Helper.telegram_id == telegram_id, Helper.revoked_at.isnot(None))
    existing: Helper | None = await session.scalar(stmt)

    if existing is not None:
        existing.revoked_at = None
        existing.username = username
        existing.display_name = display_name
        await session.flush()
        return existing

    helper = Helper(telegram_id=telegram_id, username=username, display_name=display_name)
    session.add(helper)
    await session.flush()
    return helper


async def revoke_helper(session: AsyncSession, helper_id: HelperId) -> Helper:
    """Soft-delete a helper by setting ``revoked_at``.  Idempotent."""
    helper = await session.get(Helper, helper_id)
    if helper is None:
        msg = f"Helper {helper_id} not found"
        raise NoResultFound(msg)
    if helper.revoked_at is None:
        helper.revoked_at = datetime.now(tz=UTC)
        await session.flush()
    return helper


async def list_active_helpers(session: AsyncSession) -> Sequence[Helper]:
    stmt = select(Helper).where(Helper.revoked_at.is_(None)).order_by(Helper.created_at)
    return (await session.scalars(stmt)).all()


async def get_active_helper_by_telegram_id(
    session: AsyncSession, telegram_id: TelegramId
) -> Helper | None:
    stmt = select(Helper).where(Helper.telegram_id == telegram_id, Helper.revoked_at.is_(None))
    result: Helper | None = await session.scalar(stmt)
    return result
