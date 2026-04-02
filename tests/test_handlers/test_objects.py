"""Tests for /objects, project selection, and archiving handlers."""

import uuid

from unittest.mock import AsyncMock

from aiogram import Dispatcher
from aiogram.methods import EditMessageText
from aiogram.types import InlineKeyboardMarkup, User
from sqlalchemy.exc import NoResultFound

from foreman_expense_bot.bot.keyboards.inline import (
    ArchiveActionCallback,
    ConfirmCallback,
    CreateProjectCallback,
    ProjectCallback,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_ARCHIVE, BTN_OBJECTS
from foreman_expense_bot.bot.states.project import ArchiveProjectStates, CreateProjectStates
from foreman_expense_bot.bot.states.transfer import TransferStates
from foreman_expense_bot.models.project import ProjectStatus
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


# ------------------------------------------------------------------
# /archive — archive a project
# ------------------------------------------------------------------


async def test_archive_shows_active_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman /archive shows active projects with archive action buttons."""
    projects = [make_project("ул. Ленина, 10"), make_project("ул. Пушкина, 5")]
    project_repo.list_active.return_value = projects

    update = make_message_update("/archive", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "архивации" in msg.text
    markup = msg.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    assert len(buttons) == 2
    assert buttons[0].text == "ул. Ленина, 10"
    # Verify archive action in callback data
    parsed = ProjectCallback.unpack(buttons[0].callback_data)  # type: ignore[arg-type]
    assert parsed.action == "archive"


async def test_archive_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman /archive with no active projects shows empty message."""
    project_repo.list_active.return_value = []

    update = make_message_update("/archive", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Нет активных объектов" in msg.text


async def test_archive_blocked_for_helper(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper cannot use /archive."""
    update = make_message_update("/archive", make_user(HELPER_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "только прорабу" in msg.text


async def test_archive_callback_shows_confirmation(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Clicking archive button shows confirmation prompt."""
    project = make_project("ул. Гагарина, 3")
    project_repo.get_by_id.return_value = project

    user = make_user(FOREMAN_ID)
    cb_data = ProjectCallback(action="archive", id=str(project.id)).pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "Архивировать" in last_call.text
    assert "Гагарина" in last_call.text
    assert last_call.reply_markup is not None

    # FSM state should be set
    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() == ArchiveProjectStates.waiting_confirmation


async def test_archive_callback_blocked_for_helper(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper clicking archive button is denied."""
    project = make_project("ул. Ленина, 10")
    user = make_user(HELPER_ID)
    cb_data = ProjectCallback(action="archive", id=str(project.id)).pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "только прорабу" in last_call.text


async def test_confirm_archive_archives_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Confirming archive sets project status to archived."""
    project = make_project("ул. Ленина, 10")
    project.status = ProjectStatus.archived
    project_repo.archive.return_value = project

    user = make_user(FOREMAN_ID)
    # Set up FSM state as if archive callback already happened
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.set_state(ArchiveProjectStates.waiting_confirmation)
    await state.update_data(
        pending_archive_project_id=str(project.id),
        active_project_id=str(uuid.uuid4()),  # different project is active
    )

    cb_data = ConfirmCallback(action="yes").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "архивирован" in last_call.text
    project_repo.archive.assert_awaited_once()

    # FSM state should be cleared, but active_project_id preserved (different project)
    data = await state.get_data()
    assert "active_project_id" in data
    assert await state.get_state() is None


async def test_confirm_archive_clears_active_project_if_same(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """When archiving the active project, active_project_id is cleared from FSM."""
    project = make_project("ул. Ленина, 10")
    project.status = ProjectStatus.archived
    project_repo.archive.return_value = project

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.set_state(ArchiveProjectStates.waiting_confirmation)
    await state.update_data(
        pending_archive_project_id=str(project.id),
        active_project_id=str(project.id),  # same project is active
    )

    cb_data = ConfirmCallback(action="yes").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    # active_project_id should be cleared
    data = await state.get_data()
    assert "active_project_id" not in data


async def test_cancel_archive(dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock) -> None:
    """Cancelling archive clears FSM state and preserves active_project_id."""
    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    active_id = str(uuid.uuid4())
    await state.set_state(ArchiveProjectStates.waiting_confirmation)
    await state.update_data(
        pending_archive_project_id=str(uuid.uuid4()), active_project_id=active_id
    )

    cb_data = ConfirmCallback(action="no").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "отменена" in last_call.text

    # active_project_id preserved, FSM state cleared
    data = await state.get_data()
    assert data["active_project_id"] == active_id
    assert await state.get_state() is None


# ------------------------------------------------------------------
# /archived — list archived projects
# ------------------------------------------------------------------


async def test_archived_shows_archived_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Foreman: list archived projects with archive action button."""
    archived = [
        make_project("ул. Ленина, 10", client_name="Иванов И.И."),
        make_project("ул. Пушкина, 5"),
    ]
    for p in archived:
        p.status = ProjectStatus.archived
    project_repo.get_by_status.return_value = archived

    update = make_message_update("/archived", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Архивные объекты" in msg.text
    assert "ул. Ленина, 10" in msg.text
    assert "Иванов И.И." in msg.text
    assert "ул. Пушкина, 5" in msg.text
    project_repo.get_by_status.assert_awaited_once_with(ProjectStatus.archived)
    # Foreman sees the "archive a project" button
    markup = msg.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    assert buttons[0].text == "🗄 Архивировать объект"


async def test_archived_empty(dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock) -> None:
    """No archived projects shows empty message with archive action button for foreman."""
    project_repo.get_by_status.return_value = []

    update = make_message_update("/archived", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Нет архивных объектов" in msg.text
    # Foreman still sees the action button
    assert isinstance(msg.reply_markup, InlineKeyboardMarkup)


async def test_archived_via_menu_button(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """📦 Архив button triggers the same handler as /archived."""
    project_repo.get_by_status.return_value = []

    update = make_message_update(BTN_ARCHIVE, make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Нет архивных объектов" in msg.text


async def test_archived_blocked_for_helper(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper cannot use /archived."""
    update = make_message_update("/archived", make_user(HELPER_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "только прорабу" in msg.text


async def test_archive_callback_invalid_uuid(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Archive callback with malformed UUID shows error (#6)."""
    user = make_user(FOREMAN_ID)
    cb_data = ProjectCallback(action="archive", id="not-a-uuid").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "Некорректный идентификатор" in last_call.text


async def test_confirm_archive_project_already_archived(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Confirming archive when project was already archived shows error (#3)."""
    project_repo.archive.side_effect = NoResultFound("not found")

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    active_id = str(uuid.uuid4())
    await state.set_state(ArchiveProjectStates.waiting_confirmation)
    await state.update_data(
        pending_archive_project_id=str(uuid.uuid4()), active_project_id=active_id
    )

    cb_data = ConfirmCallback(action="yes").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "не найден" in last_call.text

    # FSM cleared, active_project_id preserved
    data = await state.get_data()
    assert data["active_project_id"] == active_id
    assert await state.get_state() is None


# ------------------------------------------------------------------
# "🗄 Архивировать объект" callback — start archive from archive list
# ------------------------------------------------------------------


async def test_start_archive_callback_shows_active_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Clicking 'Архивировать объект' shows active projects with archive action."""
    projects = [make_project("ул. Ленина, 10")]
    project_repo.list_active.return_value = projects

    user = make_user(FOREMAN_ID)
    cb_data = ArchiveActionCallback(action="start").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "архивации" in last_call.text
    markup = last_call.reply_markup
    assert isinstance(markup, InlineKeyboardMarkup)
    buttons = [btn for row in markup.inline_keyboard for btn in row]
    parsed = ProjectCallback.unpack(buttons[0].callback_data)  # type: ignore[arg-type]
    assert parsed.action == "archive"


async def test_start_archive_callback_no_active_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Clicking 'Архивировать объект' with no active projects shows message."""
    project_repo.list_active.return_value = []

    user = make_user(FOREMAN_ID)
    cb_data = ArchiveActionCallback(action="start").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "Нет активных объектов" in last_call.text


async def test_start_archive_callback_blocked_for_helper(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper clicking 'Архивировать объект' is denied."""
    user = make_user(HELPER_ID)
    cb_data = ArchiveActionCallback(action="start").pack()
    update = make_callback_update(cb_data, user)
    await dp.feed_update(bot, update)

    last_call = bot.call_args_list[-1].args[0]
    assert isinstance(last_call, EditMessageText)
    assert "только прорабу" in last_call.text


# ------------------------------------------------------------------
# /objects clears stale FSM state from other flows
# ------------------------------------------------------------------


async def test_objects_clears_transfer_fsm_state(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """/objects clears lingering FSM state from another flow."""
    project_repo.list_active.return_value = [make_project("ул. Ленина, 10")]

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.set_state(TransferStates.waiting_amount)

    await dp.feed_update(bot, make_message_update("/objects", user))

    assert await state.get_state() is None
    msg = get_single_send_message(bot)
    assert "Выберите объект" in msg.text


async def test_objects_button_clears_fsm_preserves_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """🏗 Объекты button clears FSM state but preserves active_project_id."""
    project_repo.list_active.return_value = [make_project("ул. Ленина, 10")]

    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.set_state(TransferStates.waiting_amount)
    await state.update_data(active_project_id="some-id")

    await dp.feed_update(bot, make_message_update(BTN_OBJECTS, user))

    assert await state.get_state() is None
    data = await state.get_data()
    assert data["active_project_id"] == "some-id"
