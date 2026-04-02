"""Tests for /start handler."""

import uuid

from unittest.mock import AsyncMock

from aiogram import Dispatcher
from aiogram.methods import SendMessage
from aiogram.types import ReplyKeyboardMarkup

from foreman_expense_bot.bot.keyboards.main_menu import (
    BTN_ARCHIVE,
    BTN_BALANCE,
    BTN_EXPENSE,
    BTN_HELPERS,
    BTN_OBJECTS,
    BTN_TRANSFER,
)
from foreman_expense_bot.bot.states.project import CreateProjectStates
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    HELPER_ID,
    make_message_update,
    make_project,
    make_user,
)


def _get_send_message(bot: AsyncMock) -> SendMessage:
    """Extract the SendMessage method object from bot(SendMessage(...)) call."""
    bot.assert_awaited_once()
    return bot.call_args.args[0]  # type: ignore[no-any-return]


# ------------------------------------------------------------------
# Foreman tests
# ------------------------------------------------------------------


async def test_foreman_start_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman with no projects sees greeting + suggestion to create first project."""
    project_repo.list_active.return_value = []

    update = make_message_update("/start", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "Привет" in msg.text
    assert "/new" in msg.text


async def test_foreman_start_has_projects_no_active(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman with projects but no active selection sees suggestion to choose."""
    project_repo.list_active.return_value = [make_project()]

    update = make_message_update("/start", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "Привет" in msg.text
    assert "/objects" in msg.text


async def test_foreman_start_with_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman with active project sees the project address."""
    project = make_project("ул. Пушкина, 5")
    project_repo.get_by_id.return_value = project

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(project.id))

    update = make_message_update("/start", user)
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "Привет, Test" in msg.text
    assert "Пушкина" in msg.text
    assert "Отправьте текст или фото" in msg.text
    project_repo.list_active.assert_not_awaited()


async def test_foreman_start_active_project_deleted(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """If active project no longer exists, FSM is cleaned and fallback shown."""
    project_repo.get_by_id.return_value = None
    project_repo.list_active.return_value = []

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(uuid.uuid4()))

    update = make_message_update("/start", user)
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "/new" in msg.text

    # Verify FSM data was cleaned
    data = await state.get_data()
    assert data.get("active_project_id") is None


async def test_foreman_start_shows_main_menu(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Main menu keyboard is attached to the reply."""
    project_repo.list_active.return_value = []

    update = make_message_update("/start", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    markup = msg.reply_markup
    assert isinstance(markup, ReplyKeyboardMarkup)
    button_texts = {btn.text for row in markup.keyboard for btn in row}
    assert button_texts == {
        BTN_EXPENSE,
        BTN_TRANSFER,
        BTN_BALANCE,
        BTN_OBJECTS,
        BTN_HELPERS,
        BTN_ARCHIVE,
    }


# ------------------------------------------------------------------
# Helper tests
# ------------------------------------------------------------------


async def test_helper_start_suggests_objects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, helper_repo: AsyncMock
) -> None:
    """Helper without active project sees suggestion to choose one."""
    # helper_repo is used by AuthMiddleware to verify the user is an active helper.
    helper_repo.get_active_by_telegram_id.return_value = object()
    project_repo.list_active.return_value = [make_project()]

    user = make_user(HELPER_ID)
    update = make_message_update("/start", user)
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "помощник" in msg.text
    assert "/objects" in msg.text
    assert isinstance(msg.reply_markup, ReplyKeyboardMarkup)
    helper_buttons = {btn.text for row in msg.reply_markup.keyboard for btn in row}
    assert BTN_HELPERS not in helper_buttons
    assert helper_buttons == {BTN_EXPENSE, BTN_TRANSFER, BTN_BALANCE, BTN_OBJECTS}


async def test_helper_start_with_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, helper_repo: AsyncMock
) -> None:
    """Helper with active project sees the project address."""
    # helper_repo is used by AuthMiddleware to verify the user is an active helper.
    helper_repo.get_active_by_telegram_id.return_value = object()
    project = make_project("ул. Гагарина, 3")
    project_repo.get_by_id.return_value = project

    user = make_user(HELPER_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(project.id))

    update = make_message_update("/start", user)
    await dp.feed_update(bot, update)

    msg = _get_send_message(bot)
    assert "помощник" in msg.text
    assert "Гагарина" in msg.text


# ------------------------------------------------------------------
# /start clears stale FSM state
# ------------------------------------------------------------------


async def test_start_clears_fsm_state(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """/start during an active FSM flow clears the state."""
    project_repo.list_active.return_value = []

    user = make_user(FOREMAN_ID)

    # Start /new to enter FSM
    await dp.feed_update(bot, make_message_update("/new", user))
    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() == CreateProjectStates.waiting_address

    # /start should clear FSM
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("/start", user))

    assert await state.get_state() is None
    msg = _get_send_message(bot)
    assert "Привет" in msg.text


async def test_start_clears_fsm_preserves_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """/start clears FSM state but preserves active_project_id."""
    project = make_project("ул. Тестовая, 1")
    project_repo.get_by_id.return_value = project

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(project.id))

    # Enter FSM state
    await dp.feed_update(bot, make_message_update("/new", user))
    assert await state.get_state() == CreateProjectStates.waiting_address

    # /start should clear FSM state but keep active_project_id
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("/start", user))

    assert await state.get_state() is None
    data = await state.get_data()
    assert data["active_project_id"] == str(project.id)
