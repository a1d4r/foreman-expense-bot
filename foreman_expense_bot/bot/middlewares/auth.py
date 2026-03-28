"""Authentication middleware: foreman (config) + helper (DB) two-role model."""

from typing import TYPE_CHECKING, Any

import time

from enum import StrEnum

from aiogram import BaseMiddleware
from aiogram.types import Update
from loguru import logger

from foreman_expense_bot.repositories.helper_repo import get_active_helper_by_telegram_id
from foreman_expense_bot.types import TelegramId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aiogram.types import TelegramObject, User
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class UserRole(StrEnum):
    foreman = "foreman"
    helper = "helper"


class AuthMiddleware(BaseMiddleware):
    """Block unauthorized users; inject ``user_role`` into handler data."""

    def __init__(
        self,
        foreman_telegram_ids: set[TelegramId],
        session_factory: async_sessionmaker[AsyncSession],
        cache_ttl: float = 60.0,
    ) -> None:
        self._foreman_ids = foreman_telegram_ids
        self._session_factory = session_factory
        self._cache_ttl = cache_ttl
        # telegram_id -> (role | None, timestamp)
        self._cache: dict[TelegramId, tuple[UserRole | None, float]] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        event_from_user: User | None = data.get("event_from_user")
        if event_from_user is None:
            return await handler(event, data)

        telegram_id = TelegramId(event_from_user.id)
        role = await self._resolve_role(telegram_id)

        if role is None:
            logger.info("Blocked unauthorized user {}", telegram_id)
            await self._reply_unauthorized(event)
            return None

        data["user_role"] = role
        return await handler(event, data)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _resolve_role(self, telegram_id: TelegramId) -> UserRole | None:
        """Return role from cache or compute and cache it."""
        hit, role = self._get_cached(telegram_id)
        if hit:
            return role

        role = await self._compute_role(telegram_id)
        self._cache[telegram_id] = (role, time.time())
        return role

    async def _compute_role(self, telegram_id: TelegramId) -> UserRole | None:
        if telegram_id in self._foreman_ids:
            return UserRole.foreman

        async with self._session_factory() as session:
            helper = await get_active_helper_by_telegram_id(session, telegram_id)

        return UserRole.helper if helper else None

    def _get_cached(self, telegram_id: TelegramId) -> tuple[bool, UserRole | None]:
        """Return ``(hit, role)``. If ``hit`` is False, caller must compute."""
        entry = self._cache.get(telegram_id)
        if entry is None:
            return False, None
        role, ts = entry
        if time.time() - ts >= self._cache_ttl:
            del self._cache[telegram_id]
            return False, None
        return True, role

    @staticmethod
    async def _reply_unauthorized(event: TelegramObject) -> None:
        # Registered as dp.update.outer_middleware — event is always Update.
        # Guard kept as defensive programming.
        if not isinstance(event, Update):
            return
        if event.message:
            await event.message.answer("У вас нет доступа к этому боту.")
        elif event.callback_query:
            await event.callback_query.answer("У вас нет доступа к этому боту.", show_alert=True)
