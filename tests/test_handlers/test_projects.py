"""Tests for /new project creation handler."""

from unittest.mock import AsyncMock

import pytest

from aiogram import Dispatcher
from aiogram.types import ReplyKeyboardMarkup

from foreman_expense_bot.bot.keyboards.inline import ConfirmCallback
from foreman_expense_bot.bot.keyboards.main_menu import BTN_BALANCE, BTN_EXPENSE, BTN_OBJECTS
from foreman_expense_bot.bot.states.project import CreateProjectStates
from foreman_expense_bot.services.google_errors import GoogleAPIError
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    HELPER_ID,
    get_all_send_messages,
    get_last_send_message,
    make_callback_update,
    make_message_update,
    make_project,
    make_user,
)

# ------------------------------------------------------------------
# Happy path: full flow (address + client name + client email)
# ------------------------------------------------------------------


async def test_new_full_flow(dp: Dispatcher, bot: AsyncMock, project_service: AsyncMock) -> None:
    """Full /new flow: address → client name → client email → project created."""
    project = make_project("пр. Мира, 42", "Иванов И.И.", "ivanov@mail.ru")
    project_service.create_project.return_value = project

    user = make_user(FOREMAN_ID)

    # Step 1: /new
    await dp.feed_update(bot, make_message_update("/new", user))
    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("адрес" in t.lower() for t in texts)

    # Step 2: address
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("пр. Мира, 42", user))
    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("имя заказчика" in t.lower() for t in texts)

    # Step 3: client name
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("Иванов И.И.", user))
    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("email" in t.lower() for t in texts)

    # Step 4: client email
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("ivanov@mail.ru", user))

    # Verify service was called correctly
    project_service.create_project.assert_awaited_once_with(
        address="пр. Мира, 42", client_name="Иванов И.И.", client_email="ivanov@mail.ru"
    )

    # Verify success message
    msg = get_last_send_message(bot)
    assert "создан" in msg.text
    assert "пр. Мира, 42" in msg.text
    assert "ivanov@mail.ru" in msg.text

    # Verify active_project_id set in FSM
    state = dp.fsm.get_context(bot, user.id, user.id)
    data = await state.get_data()
    assert data["active_project_id"] == str(project.id)


# ------------------------------------------------------------------
# Happy path: skip optional fields
# ------------------------------------------------------------------


async def test_new_skip_all_optional(
    dp: Dispatcher, bot: AsyncMock, project_service: AsyncMock
) -> None:
    """Flow with both optional fields skipped."""
    project = make_project("ул. Пушкина, 5")
    project_service.create_project.return_value = project

    user = make_user(FOREMAN_ID)
    skip_data = ConfirmCallback(action="skip").pack()

    # Step 1: /new
    await dp.feed_update(bot, make_message_update("/new", user))

    # Step 2: address
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("ул. Пушкина, 5", user))

    # Step 3: skip client name
    bot.reset_mock()
    await dp.feed_update(bot, make_callback_update(skip_data, user))

    # Step 4: skip client email
    bot.reset_mock()
    await dp.feed_update(bot, make_callback_update(skip_data, user))

    project_service.create_project.assert_awaited_once_with(
        address="ул. Пушкина, 5", client_name=None, client_email=None
    )

    msg = get_last_send_message(bot)
    assert "создан" in msg.text
    assert "ул. Пушкина, 5" in msg.text


# ------------------------------------------------------------------
# Corner case: /new while already in FSM state
# ------------------------------------------------------------------


async def test_new_resets_existing_fsm(dp: Dispatcher, bot: AsyncMock) -> None:
    """/new during an active FSM flow resets state and starts fresh."""
    user = make_user(FOREMAN_ID)

    # Start first flow and enter some state
    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("Старый адрес", user))

    # Verify we're in waiting_client_name state
    state = dp.fsm.get_context(bot, user.id, user.id)
    current = await state.get_state()
    assert current == CreateProjectStates.waiting_client_name

    # Send /new again — should reset
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("/new", user))

    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("адрес" in t.lower() for t in texts)

    # Old FSM data should be cleared
    current = await state.get_state()
    assert current == CreateProjectStates.waiting_address
    data = await state.get_data()
    assert "address" not in data


# ------------------------------------------------------------------
# Error: helper tries /new
# ------------------------------------------------------------------


async def test_new_blocked_for_helper(
    dp: Dispatcher, bot: AsyncMock, helper_repo: AsyncMock, project_service: AsyncMock
) -> None:
    """/new from a helper should be rejected."""
    helper_repo.get_active_by_telegram_id.return_value = object()

    user = make_user(HELPER_ID)
    await dp.feed_update(bot, make_message_update("/new", user))

    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("прораб" in t.lower() for t in texts)

    project_service.create_project.assert_not_awaited()


# ------------------------------------------------------------------
# Error: service raises exception
# ------------------------------------------------------------------


async def test_new_service_error_shows_message(
    dp: Dispatcher, bot: AsyncMock, project_service: AsyncMock
) -> None:
    """If project creation fails, user sees error and FSM is cleared."""
    project_service.create_project.side_effect = GoogleAPIError(
        "Google API unavailable", status_code=503
    )

    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 1", user))

    skip_data = ConfirmCallback(action="skip").pack()
    await dp.feed_update(bot, make_callback_update(skip_data, user))

    bot.reset_mock()
    await dp.feed_update(bot, make_callback_update(skip_data, user))

    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("не удалось" in t.lower() for t in texts)

    # FSM should be cleared
    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


# ------------------------------------------------------------------
# Error: invalid email
# ------------------------------------------------------------------


async def test_new_invalid_email_rejected(
    dp: Dispatcher, bot: AsyncMock, project_service: AsyncMock
) -> None:
    """Invalid email is rejected and user can retry."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 2", user))

    skip_data = ConfirmCallback(action="skip").pack()
    await dp.feed_update(bot, make_callback_update(skip_data, user))

    # Enter invalid email
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("not-an-email", user))

    texts = [m.text for m in get_all_send_messages(bot)]
    assert any("некорректный" in t.lower() for t in texts)

    # Still in email state — service not called
    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() == CreateProjectStates.waiting_client_email
    project_service.create_project.assert_not_awaited()


# ------------------------------------------------------------------
# Corner: /new preserves active_project_id
# ------------------------------------------------------------------


async def test_new_preserves_active_project_id(dp: Dispatcher, bot: AsyncMock) -> None:
    """/new should not lose active_project_id from a previous project."""
    user = make_user(FOREMAN_ID)

    # Set an existing active_project_id
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id="old-id")

    # Start /new — FSM clears but active_project_id preserved
    await dp.feed_update(bot, make_message_update("/new", user))

    data = await state.get_data()
    assert data["active_project_id"] == "old-id"


# ------------------------------------------------------------------
# Corner: menu button / command cancels project creation FSM
# ------------------------------------------------------------------


@pytest.mark.parametrize("menu_text", [BTN_EXPENSE, BTN_OBJECTS, BTN_BALANCE])
async def test_new_menu_button_cancels_at_address(
    dp: Dispatcher, bot: AsyncMock, menu_text: str
) -> None:
    """Menu button during waiting_address cancels flow and clears FSM."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update(menu_text, user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()
    assert isinstance(msg.reply_markup, ReplyKeyboardMarkup)

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


@pytest.mark.parametrize("menu_text", [BTN_EXPENSE, BTN_OBJECTS, BTN_BALANCE])
async def test_new_menu_button_cancels_at_client_name(
    dp: Dispatcher, bot: AsyncMock, menu_text: str
) -> None:
    """Menu button during waiting_client_name cancels flow and clears FSM."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 1", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update(menu_text, user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


@pytest.mark.parametrize("menu_text", [BTN_EXPENSE, BTN_OBJECTS, BTN_BALANCE])
async def test_new_menu_button_cancels_at_client_email(
    dp: Dispatcher, bot: AsyncMock, menu_text: str
) -> None:
    """Menu button during waiting_client_email cancels flow and clears FSM."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 1", user))
    await dp.feed_update(bot, make_message_update("Иванов", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update(menu_text, user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


async def test_new_command_cancels_at_address(dp: Dispatcher, bot: AsyncMock) -> None:
    """Sending a command during waiting_address cancels flow."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("/objects", user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


async def test_new_command_cancels_at_client_name(dp: Dispatcher, bot: AsyncMock) -> None:
    """Sending a command during waiting_client_name cancels flow."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 1", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("/objects", user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


async def test_new_command_cancels_at_client_email(dp: Dispatcher, bot: AsyncMock) -> None:
    """Sending a command during waiting_client_email cancels flow."""
    user = make_user(FOREMAN_ID)

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update("ул. Тестовая, 1", user))
    await dp.feed_update(bot, make_message_update("Иванов", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("/objects", user))

    msg = get_last_send_message(bot)
    assert "отменено" in msg.text.lower()

    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


async def test_new_menu_button_preserves_active_project_id(dp: Dispatcher, bot: AsyncMock) -> None:
    """Cancelling via menu button preserves active_project_id."""
    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id="existing-id")

    await dp.feed_update(bot, make_message_update("/new", user))
    await dp.feed_update(bot, make_message_update(BTN_EXPENSE, user))

    data = await state.get_data()
    assert data["active_project_id"] == "existing-id"
