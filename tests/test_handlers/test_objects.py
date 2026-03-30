"""Tests for /objects and project selection handlers."""

import uuid

from unittest.mock import AsyncMock

from aiogram import Dispatcher
from aiogram.methods import EditMessageText
from aiogram.types import InlineKeyboardMarkup

from foreman_expense_bot.bot.keyboards.inline import ProjectCallback
from foreman_expense_bot.bot.keyboards.main_menu import BTN_OBJECTS
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    get_single_send_message,
    make_callback_update,
    make_message_update,
    make_project,
    make_user,
)

# ------------------------------------------------------------------
# /objects — list projects
# ------------------------------------------------------------------


async def test_objects_with_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Three active projects -> inline keyboard with 3 buttons."""
    projects = [
        make_project("ул. Ленина, 10"),
        make_project("ул. Пушкина, 5"),
        make_project("пр. Мира, 42"),
    ]
    project_repo.list_active.return_value = projects

    update = make_message_update("/objects", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Выберите объект" in msg.text
    markup = msg.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    assert len(buttons) == 3
    assert buttons[0].text == "ул. Ленина, 10"
    assert buttons[1].text == "ул. Пушкина, 5"
    assert buttons[2].text == "пр. Мира, 42"


async def test_objects_empty(dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock) -> None:
    """No projects -> suggestion to create one."""
    project_repo.list_active.return_value = []

    update = make_message_update("/objects", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "/new" in msg.text


async def test_objects_via_button(dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock) -> None:
    """The reply keyboard button triggers the same handler."""
    projects = [make_project("ул. Ленина, 10")]
    project_repo.list_active.return_value = projects

    update = make_message_update(BTN_OBJECTS, make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Выберите объект" in msg.text


# ------------------------------------------------------------------
# Inline callback — select project
# ------------------------------------------------------------------


async def test_select_project_shows_info(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Selecting a project sets active_project_id and shows brief info."""
    project = make_project("ул. Гагарина, 3", client_name="Иванов И.И.")
    project_repo.get_by_id.return_value = project

    user = make_user(FOREMAN_ID)
    cb_data = ProjectCallback(action="select", id=str(project.id)).pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "Гагарина" in last_call.text
    assert "Активный объект" in last_call.text
    assert "Иванов И.И." in last_call.text

    # Verify FSM data
    state = dp.fsm.get_context(bot, user.id, user.id)
    data = await state.get_data()
    assert data["active_project_id"] == str(project.id)


async def test_select_project_without_client(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Selecting a project without client_name does not show client line."""
    project = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = project

    user = make_user(FOREMAN_ID)
    cb_data = ProjectCallback(action="select", id=str(project.id)).pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "Заказчик" not in last_call.text


async def test_select_deleted_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Selecting a project that no longer exists shows an error."""
    project_repo.get_by_id.return_value = None

    cb_data = ProjectCallback(action="select", id=str(uuid.uuid4())).pack()
    update = make_callback_update(cb_data, make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "не найден" in last_call.text
