"""Tests for helper management handlers."""

import uuid

from unittest.mock import AsyncMock

import pytest

from aiogram import Dispatcher
from aiogram.types import InlineKeyboardMarkup, User

from foreman_expense_bot.bot.keyboards.inline import HelperCallback, ManageHelperCallback
from foreman_expense_bot.bot.keyboards.main_menu import BTN_BALANCE, BTN_EXPENSE, BTN_HELPERS
from foreman_expense_bot.models.helper import Helper
from foreman_expense_bot.repositories.exceptions import HelperAlreadyActiveError
from foreman_expense_bot.types import HelperId, TelegramId
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    HELPER_ID,
    get_all_send_messages,
    get_last_send_message,
    make_callback_update,
    make_forwarded_hidden_update,
    make_forwarded_message_update,
    make_message_update,
    make_user,
)

NEW_HELPER_ID = TelegramId(333_333_333)


@pytest.fixture
def foreman() -> User:
    return make_user(FOREMAN_ID)


@pytest.fixture
def helper_user() -> User:
    return make_user(HELPER_ID)


def _make_helper(
    telegram_id: TelegramId = NEW_HELPER_ID,
    username: str | None = "helper_user",
    display_name: str | None = "Helper Name",
) -> Helper:
    return Helper(
        id=uuid.uuid4(), telegram_id=telegram_id, username=username, display_name=display_name
    )


# ------------------------------------------------------------------
# Happy: /helpers shows empty list, then add via forwarded message
# ------------------------------------------------------------------


async def test_helpers_empty_list(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """/helpers with no helpers shows 'no helpers' message and add button."""
    helper_repo.list_active.return_value = []
    await dp.feed_update(bot, make_message_update("/helpers", foreman))

    last = get_last_send_message(bot)
    assert "Помощников пока нет" in last.text
    assert last.reply_markup is not None
    assert isinstance(last.reply_markup, InlineKeyboardMarkup)
    # Should have the "add" button
    buttons = last.reply_markup.inline_keyboard
    assert any("Добавить" in btn.text for row in buttons for btn in row)


async def test_helpers_list_with_helpers(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """/helpers with existing helpers shows the list."""
    helpers = [_make_helper(), _make_helper(TelegramId(444), "second", "Second Helper")]
    helper_repo.list_active.return_value = helpers
    await dp.feed_update(bot, make_message_update("/helpers", foreman))

    last = get_last_send_message(bot)
    assert "Помощники:" in last.text
    assert "Helper Name" in last.text
    assert "Second Helper" in last.text


async def test_add_helper_via_forward(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Full flow: /helpers → add → forward message → helper added."""
    helper_repo.list_active.return_value = []

    # Step 1: /helpers
    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()

    # Step 2: click "add"
    helper_repo.list_active.return_value = []
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    last = get_last_send_message(bot)
    assert "Перешлите сообщение" in last.text
    bot.reset_mock()

    # Step 3: forward a message
    new_helper = _make_helper()
    helper_repo.add.return_value = new_helper
    helper_repo.list_active.return_value = [new_helper]

    forwarded_user = User(
        id=NEW_HELPER_ID,
        is_bot=False,
        first_name="Helper",
        last_name="Name",
        username="helper_user",
    )
    update = make_forwarded_message_update(foreman, forwarded_user)
    await dp.feed_update(bot, update)

    helper_repo.add.assert_awaited_once_with(
        telegram_id=NEW_HELPER_ID, username="helper_user", display_name="Helper Name"
    )
    messages = get_all_send_messages(bot)
    texts = [m.text for m in messages]
    assert any("добавлен" in t for t in texts)
    # Updated list should be shown
    assert any("Помощники:" in t for t in texts)


# ------------------------------------------------------------------
# Happy: revoke helper
# ------------------------------------------------------------------


async def test_revoke_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Click revoke button → helper removed from list."""
    helper = _make_helper()
    helper_repo.list_active.return_value = [helper]

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()

    # Click revoke
    helper_repo.revoke.return_value = helper
    helper_repo.list_active.return_value = []
    cb_data = HelperCallback(action="revoke", id=str(helper.id)).pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))

    helper_repo.revoke.assert_awaited_once_with(HelperId(helper.id))
    messages = get_all_send_messages(bot)
    texts = [m.text for m in messages]
    assert any("удалён" in t for t in texts)
    assert any("Помощников пока нет" in t for t in texts)


# ------------------------------------------------------------------
# Happy: re-add revoked helper (reactivation)
# ------------------------------------------------------------------


async def test_reactivate_revoked_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Forwarding a message from a previously revoked helper reactivates them."""
    helper_repo.list_active.return_value = []

    # Start add flow
    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    # Forward message — repo.add handles reactivation internally
    reactivated = _make_helper()
    helper_repo.add.return_value = reactivated
    helper_repo.list_active.return_value = [reactivated]

    forwarded_user = User(
        id=NEW_HELPER_ID,
        is_bot=False,
        first_name="Helper",
        last_name="Name",
        username="helper_user",
    )
    update = make_forwarded_message_update(foreman, forwarded_user)
    await dp.feed_update(bot, update)

    helper_repo.add.assert_awaited_once()
    messages = get_all_send_messages(bot)
    texts = [m.text for m in messages]
    assert any("добавлен" in t for t in texts)


# ------------------------------------------------------------------
# Corner: add already active helper
# ------------------------------------------------------------------


async def test_add_already_active_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Forwarding a message from an already active helper shows info message."""
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    # repo.add raises IntegrityError for duplicate active helper
    helper_repo.add.side_effect = HelperAlreadyActiveError(NEW_HELPER_ID)
    existing = _make_helper()
    helper_repo.list_active.return_value = [existing]

    forwarded_user = User(
        id=NEW_HELPER_ID,
        is_bot=False,
        first_name="Helper",
        last_name="Name",
        username="helper_user",
    )
    update = make_forwarded_message_update(foreman, forwarded_user)
    await dp.feed_update(bot, update)

    messages = get_all_send_messages(bot)
    texts = [m.text for m in messages]
    assert any("уже является" in t for t in texts)


# ------------------------------------------------------------------
# Corner: forwarded message with hidden sender (privacy)
# ------------------------------------------------------------------


async def test_forward_hidden_sender(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Forwarding from a user with hidden identity shows error."""
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    update = make_forwarded_hidden_update(foreman, "Secret User")
    await dp.feed_update(bot, update)

    last = get_last_send_message(bot)
    assert "скрыта пересылка" in last.text


# ------------------------------------------------------------------
# Corner: non-forwarded message in add state
# ------------------------------------------------------------------


async def test_invalid_input_in_add_state(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Sending plain text in add state shows prompt to forward."""
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("some random text", foreman))

    last = get_last_send_message(bot)
    assert "Перешлите сообщение" in last.text


# ------------------------------------------------------------------
# Corner: cancel add flow
# ------------------------------------------------------------------


async def test_cancel_add_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """/cancel during add flow returns to helper list."""
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    helper_repo.list_active.return_value = []
    await dp.feed_update(bot, make_message_update("/cancel", foreman))

    last = get_last_send_message(bot)
    assert "Помощников пока нет" in last.text


# ------------------------------------------------------------------
# Corner: forward bot message
# ------------------------------------------------------------------


async def test_forward_bot_message(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Forwarding a message from a bot shows error."""
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    bot_user = User(id=999, is_bot=True, first_name="SomeBot", username="some_bot")
    update = make_forwarded_message_update(foreman, bot_user)
    await dp.feed_update(bot, update)

    last = get_last_send_message(bot)
    assert "бота" in last.text.lower()


# ------------------------------------------------------------------
# Error: helper tries /helpers → denied
# ------------------------------------------------------------------


async def test_helper_denied_helpers_command(
    dp: Dispatcher, bot: AsyncMock, helper_user: User, helper_repo: AsyncMock
) -> None:
    """Helper role user is denied access to /helpers."""
    # Auth middleware needs to see this user as a helper
    helper_repo.get_active_by_telegram_id.return_value = _make_helper(
        telegram_id=HELPER_ID, display_name="Test Helper"
    )

    await dp.feed_update(bot, make_message_update("/helpers", helper_user))

    last = get_last_send_message(bot)
    assert "только прорабу" in last.text.lower()


# ------------------------------------------------------------------
# Button «👷 Помощники» tests
# ------------------------------------------------------------------


async def test_helpers_button_shows_list(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Pressing the helpers button shows the same list as /helpers."""
    helpers = [_make_helper()]
    helper_repo.list_active.return_value = helpers

    await dp.feed_update(bot, make_message_update(BTN_HELPERS, foreman))

    last = get_last_send_message(bot)
    assert "Помощники:" in last.text
    assert isinstance(last.reply_markup, InlineKeyboardMarkup)


async def test_helpers_button_denied_for_helper(
    dp: Dispatcher, bot: AsyncMock, helper_user: User, helper_repo: AsyncMock
) -> None:
    """Helper role user pressing the button is denied."""
    helper_repo.get_active_by_telegram_id.return_value = _make_helper(
        telegram_id=HELPER_ID, display_name="Test Helper"
    )

    await dp.feed_update(bot, make_message_update(BTN_HELPERS, helper_user))

    last = get_last_send_message(bot)
    assert "только прорабу" in last.text.lower()


# ------------------------------------------------------------------
# Corner: menu button cancels add-helper flow
# ------------------------------------------------------------------


@pytest.mark.parametrize("menu_text", [BTN_EXPENSE, BTN_BALANCE])
async def test_menu_button_cancels_add_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock, menu_text: str
) -> None:
    """Menu button during add-helper flow cancels and clears FSM.

    Only buttons handled by routers AFTER helpers_router reach handle_invalid_input.
    BTN_EXPENSE (expenses_router) and BTN_BALANCE (balance_router) are included after helpers.
    """
    helper_repo.list_active.return_value = []

    # Start add flow
    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    # Press a menu button
    await dp.feed_update(bot, make_message_update(menu_text, foreman))

    last = get_last_send_message(bot)
    assert "отменено" in last.text.lower()

    state = dp.fsm.get_context(bot, foreman.id, foreman.id)
    assert await state.get_state() is None


async def test_menu_button_cancels_add_helper_preserves_active_project(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Cancelling add-helper via menu button preserves active_project_id."""
    helper_repo.list_active.return_value = []

    state = dp.fsm.get_context(bot, foreman.id, foreman.id)
    await state.update_data(active_project_id="existing-id")

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update(BTN_EXPENSE, foreman))

    data = await state.get_data()
    assert data["active_project_id"] == "existing-id"


async def test_command_cancels_add_helper(
    dp: Dispatcher, bot: AsyncMock, foreman: User, helper_repo: AsyncMock
) -> None:
    """Command during add-helper flow cancels and clears FSM.

    /balance is in balance_router (included after helpers_router),
    so it reaches handle_invalid_input.
    """
    helper_repo.list_active.return_value = []

    await dp.feed_update(bot, make_message_update("/helpers", foreman))
    bot.reset_mock()
    cb_data = ManageHelperCallback(action="add").pack()
    await dp.feed_update(bot, make_callback_update(cb_data, foreman))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("/balance", foreman))

    last = get_last_send_message(bot)
    assert "отменено" in last.text.lower()

    state = dp.fsm.get_context(bot, foreman.id, foreman.id)
    assert await state.get_state() is None
