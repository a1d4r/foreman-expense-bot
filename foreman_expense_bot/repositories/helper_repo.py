from typing import TYPE_CHECKING

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession

from foreman_expense_bot.models.helper import Helper

if TYPE_CHECKING:
    from collections.abc import Sequence

    from foreman_expense_bot.types import HelperId, TelegramId


class HelperRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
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
        stmt = select(Helper).where(
            Helper.telegram_id == telegram_id, Helper.revoked_at.isnot(None)
        )
        existing: Helper | None = await self._session.scalar(stmt)

        if existing is not None:
            existing.revoked_at = None
            existing.username = username
            existing.display_name = display_name
            await self._session.flush()
            return existing

        helper = Helper(telegram_id=telegram_id, username=username, display_name=display_name)
        self._session.add(helper)
        await self._session.flush()
        return helper

    async def revoke(self, helper_id: HelperId) -> Helper:
        """Soft-delete a helper by setting ``revoked_at``.  Idempotent."""
        helper = await self._session.get(Helper, helper_id)
        if helper is None:
            msg = f"Helper {helper_id} not found"
            raise NoResultFound(msg)
        if helper.revoked_at is None:
            helper.revoked_at = datetime.now(tz=UTC)
            await self._session.flush()
        return helper

    async def list_active(self) -> Sequence[Helper]:
        stmt = select(Helper).where(Helper.revoked_at.is_(None)).order_by(Helper.created_at)
        return (await self._session.scalars(stmt)).all()

    async def get_active_by_telegram_id(self, telegram_id: TelegramId) -> Helper | None:
        stmt = select(Helper).where(Helper.telegram_id == telegram_id, Helper.revoked_at.is_(None))
        result: Helper | None = await self._session.scalar(stmt)
        return result
