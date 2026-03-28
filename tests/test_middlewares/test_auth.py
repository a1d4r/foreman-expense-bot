"""Tests for AuthMiddleware: foreman/helper roles, blocking, caching."""

from typing import TYPE_CHECKING, Any

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
import time_machine

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from foreman_expense_bot.bot.middlewares.auth import AuthMiddleware, UserRole
from foreman_expense_bot.repositories.helper_repo import HelperRepo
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


@pytest.fixture
def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
async def mock_container(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncMock]:
    """Mock dishka container that provides HelperRepo with a real DB session."""
    container = AsyncMock()
    sessions: list[AsyncSession] = []

    def _get_side_effect(cls: type) -> object:
        if cls is HelperRepo:
            session = session_factory()
            sessions.append(session)
            return HelperRepo(session)
        msg = f"No provider for {cls}"
        raise KeyError(msg)

    container.get = AsyncMock(side_effect=_get_side_effect)
    yield container
    for session in sessions:
        await session.close()


@pytest.fixture
def middleware() -> AuthMiddleware:
    return AuthMiddleware(foreman_telegram_ids={FOREMAN_ID})


def _data(user: User, container: AsyncMock) -> dict[str, Any]:
    return {"event_from_user": user, "dishka_container": container}


async def test_foreman_passes(middleware: AuthMiddleware, mock_container: AsyncMock) -> None:
    handler = AsyncMock()
    user = _make_user(FOREMAN_ID)
    update = _make_message_update(user)
    data = _data(user, mock_container)

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert data["user_role"] == UserRole.foreman


async def test_helper_passes(
    middleware: AuthMiddleware, db_session: AsyncSession, mock_container: AsyncMock
) -> None:
    repo = HelperRepo(db_session)
    await repo.add(telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)
    update = _make_message_update(user)
    data = _data(user, mock_container)

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert data["user_role"] == UserRole.helper


async def test_event_without_user_passes(
    middleware: AuthMiddleware, mock_container: AsyncMock
) -> None:
    handler = AsyncMock()
    update = Update(update_id=1)
    data: dict[str, Any] = {"dishka_container": mock_container}

    await middleware(handler, update, data)

    handler.assert_awaited_once_with(update, data)
    assert "user_role" not in data


async def test_unauthorized_blocked_message(
    middleware: AuthMiddleware, mock_container: AsyncMock
) -> None:
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    update = _make_message_update(user)
    assert update.message is not None
    mock_answer = _mock_answer(update.message)
    data = _data(user, mock_container)

    await middleware(handler, update, data)

    handler.assert_not_awaited()
    mock_answer.assert_awaited_once_with("У вас нет доступа к этому боту.")


async def test_unauthorized_blocked_callback(
    middleware: AuthMiddleware, mock_container: AsyncMock
) -> None:
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    update = _make_callback_update(user)
    assert update.callback_query is not None
    mock_answer = _mock_answer(update.callback_query)
    data = _data(user, mock_container)

    await middleware(handler, update, data)

    handler.assert_not_awaited()
    mock_answer.assert_awaited_once_with("У вас нет доступа к этому боту.", show_alert=True)


async def test_unauthorized_silent_for_unsupported_update_type(
    middleware: AuthMiddleware, mock_container: AsyncMock
) -> None:
    """Update without message/callback_query blocks silently."""
    handler = AsyncMock()
    user = _make_user(STRANGER_ID)
    chat = Chat(id=-1001234, type="channel")
    channel_post = Message(message_id=1, date=datetime.now(tz=UTC), chat=chat, text="hello")
    update = Update(update_id=1, channel_post=channel_post)
    data = _data(user, mock_container)

    result = await middleware(handler, update, data)

    handler.assert_not_awaited()
    assert result is None


async def test_revoked_helper_blocked(
    middleware: AuthMiddleware, db_session: AsyncSession, mock_container: AsyncMock
) -> None:
    repo = HelperRepo(db_session)
    helper = await repo.add(telegram_id=HELPER_ID, username="helper")
    await repo.revoke(helper.id)
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)
    update = _make_message_update(user)
    assert update.message is not None
    _mock_answer(update.message)
    data = _data(user, mock_container)

    await middleware(handler, update, data)

    handler.assert_not_awaited()


async def test_cache_prevents_repeated_db_queries(
    middleware: AuthMiddleware, db_session: AsyncSession, mock_container: AsyncMock
) -> None:
    repo = HelperRepo(db_session)
    await repo.add(telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    data1 = _data(user, mock_container)
    await middleware(handler, _make_message_update(user), data1)
    assert data1["user_role"] == UserRole.helper

    with patch.object(HelperRepo, "get_active_by_telegram_id") as mock_db:
        data2 = _data(user, mock_container)
        await middleware(handler, _make_message_update(user), data2)
        assert data2["user_role"] == UserRole.helper
        mock_db.assert_not_called()


async def test_cache_expires_after_ttl(
    middleware: AuthMiddleware, db_session: AsyncSession, mock_container: AsyncMock
) -> None:
    repo = HelperRepo(db_session)
    helper = await repo.add(telegram_id=HELPER_ID, username="helper")
    await db_session.commit()

    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    with time_machine.travel(0, tick=False) as traveller:
        data1 = _data(user, mock_container)
        await middleware(handler, _make_message_update(user), data1)
        assert data1["user_role"] == UserRole.helper

        await repo.revoke(helper.id)
        await db_session.commit()

        traveller.shift(61)
        update2 = _make_message_update(user)
        assert update2.message is not None
        _mock_answer(update2.message)
        data2 = _data(user, mock_container)
        await middleware(handler, update2, data2)
        assert "user_role" not in data2


async def test_new_helper_accessible_after_cache_expires(
    middleware: AuthMiddleware, db_session: AsyncSession, mock_container: AsyncMock
) -> None:
    handler = AsyncMock()
    user = _make_user(HELPER_ID)

    with time_machine.travel(0, tick=False) as traveller:
        update1 = _make_message_update(user)
        assert update1.message is not None
        _mock_answer(update1.message)
        data1 = _data(user, mock_container)
        await middleware(handler, update1, data1)
        handler.assert_not_awaited()

        repo = HelperRepo(db_session)
        await repo.add(telegram_id=HELPER_ID, username="helper")
        await db_session.commit()

        traveller.shift(61)
        data2 = _data(user, mock_container)
        await middleware(handler, _make_message_update(user), data2)
        assert data2["user_role"] == UserRole.helper


async def test_foreman_does_not_query_db(
    middleware: AuthMiddleware, mock_container: AsyncMock
) -> None:
    with patch.object(HelperRepo, "get_active_by_telegram_id") as mock_db:
        handler = AsyncMock()
        user = _make_user(FOREMAN_ID)
        update = _make_message_update(user)
        data = _data(user, mock_container)

        await middleware(handler, update, data)

        assert data["user_role"] == UserRole.foreman
        mock_db.assert_not_called()
