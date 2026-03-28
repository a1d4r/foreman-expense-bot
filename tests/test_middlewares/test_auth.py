"""Tests for AuthMiddleware: foreman/helper roles, blocking, caching."""

from typing import Any

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
import time_machine

from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from foreman_expense_bot.bot.middlewares.auth import AuthMiddleware, UserRole
from foreman_expense_bot.repositories.helper_repo import add_helper, revoke_helper
from foreman_expense_bot.types import TelegramId

FOREMAN_ID = TelegramId(111_111_111)
HELPER_ID = TelegramId(222_222_222)
STRANGER_ID = TelegramId(999_999_999)


def _make_user(telegram_id: TelegramId) -> User:
    return User(id=telegram_id, is_bot=False, first_name="Test")


def _make_message_update(user: User) -> Update:
    chat = Chat(id=user.id, type="private")
    message = Message(
        message_id=1, date=datetime.now(tz=UTC), chat=chat, from_user=user, text="/start"
    )
    return Update(update_id=1, message=message)


def _make_callback_update(user: User) -> Update:
    chat = Chat(id=user.id, type="private")
    message = Message(
        message_id=1, date=datetime.now(tz=UTC), chat=chat, from_user=user, text="/start"
    )
    callback_query = CallbackQuery(
        id="test_cb", chat_instance="test", from_user=user, message=message, data="test"
    )
    return Update(update_id=2, callback_query=callback_query)


def _mock_answer(obj: Message | CallbackQuery) -> AsyncMock:
    """Set a mock ``answer`` on a frozen aiogram pydantic model.

    Uses ``object.__setattr__`` to bypass pydantic's frozen check — the same
    mechanism aiogram itself uses in ``TelegramObject.set_bot()``.
    """
    mock = AsyncMock()
    object.__setattr__(obj, "answer", mock)  # noqa: PLC2801  # bypass pydantic frozen
    return mock


# Middleware creates its own sessions via session_factory for DB queries,
# while tests use db_session for setup (add_helper etc.). Both share the
# same engine, so committed data is visible to the middleware's sessions.
@pytest.fixture
def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def middleware(session_factory: async_sessionmaker[AsyncSession]) -> AuthMiddleware:
    return AuthMiddleware(foreman_telegram_ids={FOREMAN_ID}, session_factory=session_factory)


async def test_foreman_passes(middleware: AuthMiddleware) -> None:
    handler = AsyncMock()
    user = _make_user(FOREMAN_ID)
    update = _make_message_update(user)
    data: dict[str, Any] = {"event_from_user": user}

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert data["user_role"] == UserRole.foreman


async def test_helper_passes(middleware: AuthMiddleware, db_session: AsyncSession) -> None:
    await add_helper(db_session, telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)
    update = _make_message_update(user)
    data: dict[str, Any] = {"event_from_user": user}

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert data["user_role"] == UserRole.helper


async def test_event_without_user_passes(middleware: AuthMiddleware) -> None:
    handler = AsyncMock()
    update = Update(update_id=1)
    data: dict[str, Any] = {}

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert "user_role" not in data


async def test_unauthorized_blocked_message(middleware: AuthMiddleware) -> None:
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    update = _make_message_update(user)
    assert update.message is not None
    mock_answer = _mock_answer(update.message)
    data: dict[str, Any] = {"event_from_user": user}

    await middleware(handler, update, data)

    handler.assert_not_awaited()
    mock_answer.assert_awaited_once_with("У вас нет доступа к этому боту.")


async def test_unauthorized_blocked_callback(middleware: AuthMiddleware) -> None:
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    update = _make_callback_update(user)
    assert update.callback_query is not None
    mock_answer = _mock_answer(update.callback_query)
    data: dict[str, Any] = {"event_from_user": user}

    await middleware(handler, update, data)

    handler.assert_not_awaited()
    mock_answer.assert_awaited_once_with("У вас нет доступа к этому боту.", show_alert=True)


async def test_unauthorized_silent_for_unsupported_update_type(middleware: AuthMiddleware) -> None:
    """Update without message/callback_query blocks silently."""
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    chat = Chat(id=-1001234, type="channel")
    channel_post = Message(message_id=1, date=datetime.now(tz=UTC), chat=chat, text="hello")
    update = Update(update_id=1, channel_post=channel_post)
    data: dict[str, Any] = {"event_from_user": user}

    result = await middleware(handler, update, data)

    handler.assert_not_awaited()
    assert result is None


async def test_revoked_helper_blocked(
    middleware: AuthMiddleware, db_session: AsyncSession
) -> None:
    helper = await add_helper(db_session, telegram_id=HELPER_ID, username="helper")
    await revoke_helper(db_session, helper.id)
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)
    update = _make_message_update(user)
    assert update.message is not None
    _mock_answer(update.message)
    data: dict[str, Any] = {"event_from_user": user}

    await middleware(handler, update, data)

    handler.assert_not_awaited()


async def test_cache_prevents_repeated_db_queries(
    middleware: AuthMiddleware, db_session: AsyncSession
) -> None:
    await add_helper(db_session, telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    data1: dict[str, Any] = {"event_from_user": user}
    await middleware(handler, _make_message_update(user), data1)
    assert data1["user_role"] == UserRole.helper

    with patch(
        "foreman_expense_bot.bot.middlewares.auth.get_active_helper_by_telegram_id"
    ) as mock_db:
        data2: dict[str, Any] = {"event_from_user": user}
        await middleware(handler, _make_message_update(user), data2)
        assert data2["user_role"] == UserRole.helper
        mock_db.assert_not_called()


async def test_cache_expires_after_ttl(
    middleware: AuthMiddleware, db_session: AsyncSession
) -> None:
    helper = await add_helper(db_session, telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    with time_machine.travel(0, tick=False) as traveller:
        data1: dict[str, Any] = {"event_from_user": user}
        await middleware(handler, _make_message_update(user), data1)
        assert data1["user_role"] == UserRole.helper

        await revoke_helper(db_session, helper.id)
        await db_session.commit()

        traveller.shift(61)
        data2: dict[str, Any] = {"event_from_user": user}
        update2 = _make_message_update(user)
        assert update2.message is not None
        _mock_answer(update2.message)
        await middleware(handler, update2, data2)
        assert "user_role" not in data2


async def test_new_helper_accessible_after_cache_expires(
    middleware: AuthMiddleware, db_session: AsyncSession
) -> None:
    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    with time_machine.travel(0, tick=False) as traveller:
        data1: dict[str, Any] = {"event_from_user": user}
        update1 = _make_message_update(user)
        assert update1.message is not None
        _mock_answer(update1.message)
        await middleware(handler, update1, data1)
        handler.assert_not_awaited()

        await add_helper(db_session, telegram_id=HELPER_ID, username="helper")
        await db_session.commit()

        traveller.shift(61)
        data2: dict[str, Any] = {"event_from_user": user}
        await middleware(handler, _make_message_update(user), data2)
        assert data2["user_role"] == UserRole.helper


async def test_foreman_does_not_query_db(middleware: AuthMiddleware) -> None:
    with patch(
        "foreman_expense_bot.bot.middlewares.auth.get_active_helper_by_telegram_id"
    ) as mock_db:
        handler = AsyncMock()
        user = _make_user(FOREMAN_ID)
        update = _make_message_update(user)
        data: dict[str, Any] = {"event_from_user": user}

        await middleware(handler, update, data)

        assert data["user_role"] == UserRole.foreman
        mock_db.assert_not_called()
