"""Tests for /objects and project selection handlers."""

import uuid

from unittest.mock import AsyncMock

from aiogram import Dispatcher
from aiogram.methods import EditMessageText
from aiogram.types import InlineKeyboardMarkup, User

from foreman_expense_bot.bot.keyboards.inline import CreateProjectCallback, ProjectCallback
from foreman_expense_bot.bot.keyboards.main_menu import BTN_OBJECTS
from foreman_expense_bot.bot.states.project import CreateProjectStates
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    HELPER_ID,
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
    assert len(buttons) == 4
    assert buttons[0].text == "ул. Ленина, 10"
    assert buttons[1].text == "ул. Пушкина, 5"
    assert buttons[2].text == "пр. Мира, 42"
    assert buttons[3].text == "➕ Новый объект"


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


# ------------------------------------------------------------------
# Helper role: /objects access and UX
# ------------------------------------------------------------------


async def test_helper_sees_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper can list all projects via /objects."""
    project_repo.list_active.return_value = [make_project("ул. Ленина, 10")]

    update = make_message_update("/objects", make_user(HELPER_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Выберите объект" in msg.text


async def test_helper_no_projects_no_new_suggestion(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """When no projects exist, helper sees message without /new suggestion."""
    project_repo.list_active.return_value = []

    update = make_message_update("/objects", make_user(HELPER_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Объектов пока нет" in msg.text
    assert "/new" not in msg.text


async def test_separate_active_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper and foreman store independent active_project_id in FSM."""
    helper_user = User(id=HELPER_ID, is_bot=False, first_name="Иван")
    foreman_user = make_user(FOREMAN_ID)

    project_a = make_project("Объект А")
    project_b = make_project("Объект Б")
    project_repo.get_by_id.side_effect = lambda pid: (
        project_a if pid == project_a.id else project_b
    )

    helper_state = dp.fsm.get_context(bot, helper_user.id, helper_user.id)
    await helper_state.update_data(active_project_id=str(project_a.id))

    foreman_state = dp.fsm.get_context(bot, foreman_user.id, foreman_user.id)
    await foreman_state.update_data(active_project_id=str(project_b.id))

    helper_data = await helper_state.get_data()
    foreman_data = await foreman_state.get_data()
    assert helper_data["active_project_id"] == str(project_a.id)
    assert foreman_data["active_project_id"] == str(project_b.id)
    assert helper_data["active_project_id"] != foreman_data["active_project_id"]


# ------------------------------------------------------------------
# "➕ Новый объект" button visibility
# ------------------------------------------------------------------


async def test_foreman_sees_new_project_button(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman sees the '➕ Новый объект' button in the project list."""
    project_repo.list_active.return_value = [make_project("ул. Ленина, 10")]

    update = make_message_update("/objects", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    markup = msg.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    assert len(buttons) == 2
    assert buttons[-1].text == "➕ Новый объект"


async def test_helper_does_not_see_new_project_button(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper does NOT see the '➕ Новый объект' button."""
    project_repo.list_active.return_value = [make_project("ул. Ленина, 10")]

    update = make_message_update("/objects", make_user(HELPER_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    markup = msg.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    assert len(buttons) == 1
    assert buttons[0].text == "ул. Ленина, 10"


# ------------------------------------------------------------------
# "➕ Новый объект" callback — start FSM
# ------------------------------------------------------------------


async def test_create_project_callback_starts_fsm(dp: Dispatcher, bot: AsyncMock) -> None:
    """Foreman clicking '➕ Новый объект' enters CreateProjectStates.waiting_address."""
    user = make_user(FOREMAN_ID)
    cb_data = CreateProjectCallback(action="new").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "адрес" in last_call.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() == CreateProjectStates.waiting_address


async def test_create_project_callback_blocked_for_helper(dp: Dispatcher, bot: AsyncMock) -> None:
    """Helper clicking '➕ Новый объект' is denied."""
    user = make_user(HELPER_ID)
    cb_data = CreateProjectCallback(action="new").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "только прорабу" in last_call.text
