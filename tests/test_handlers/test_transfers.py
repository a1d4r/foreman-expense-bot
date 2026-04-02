"""Tests for transfer recording handlers."""

from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from aiogram import Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.types import User

from foreman_expense_bot.bot.keyboards.inline import (
    ConfirmCallback,
    PaymentMethodCallback,
    TransferPurposeCallback,
)
from foreman_expense_bot.services.google_errors import GoogleAPIError
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    get_last_send_message,
    make_callback_update,
    make_message_update,
    make_project,
    make_user,
)

# ------------------------------------------------------------------
# Shared fixtures
# ------------------------------------------------------------------


@pytest.fixture
def project(project_repo: AsyncMock):
    p = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = p
    return p


@pytest.fixture
def user() -> User:
    return make_user(FOREMAN_ID)


@pytest_asyncio.fixture
async def fsm_with_project(dp: Dispatcher, bot: AsyncMock, project, user: User) -> FSMContext:
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(project.id))
    return state


# ------------------------------------------------------------------
# Helper: navigate FSM to confirmation step
# ------------------------------------------------------------------


async def _navigate_to_confirmation(
    dp: Dispatcher,
    bot: AsyncMock,
    user: User,
    *,
    amount: str = "600000",
    payment_method: str = "Наличные",
    purpose: str = "Аванс",
) -> None:
    """Walk through /transfer → amount → method → purpose to reach confirmation."""
    await dp.feed_update(bot, make_message_update("/transfer", user))
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update(amount, user))
    bot.reset_mock()
    await dp.feed_update(
        bot, make_callback_update(PaymentMethodCallback(value=payment_method).pack(), user)
    )
    bot.reset_mock()
    await dp.feed_update(
        bot, make_callback_update(TransferPurposeCallback(value=purpose).pack(), user)
    )
    bot.reset_mock()


# ------------------------------------------------------------------
# Happy path: /transfer → amount → payment method → purpose → confirm
# ------------------------------------------------------------------


async def test_transfer_start(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """/transfer shows current object and asks for amount."""
    await dp.feed_update(bot, make_message_update("/transfer", user))

    last = get_last_send_message(bot)
    assert "ул. Ленина, 10" in last.text
    assert "сумму" in last.text.lower()


async def test_transfer_fsm_flow(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Amount → payment method → purpose → confirmation preview."""
    await dp.feed_update(bot, make_message_update("/transfer", user))
    bot.reset_mock()

    # Amount → payment method keyboard
    await dp.feed_update(bot, make_message_update("600000", user))
    last = get_last_send_message(bot)
    assert "Способ оплаты" in last.text
    assert last.reply_markup is not None
    bot.reset_mock()

    # Payment method → purpose keyboard
    await dp.feed_update(
        bot, make_callback_update(PaymentMethodCallback(value="Наличные").pack(), user)
    )
    last = get_last_send_message(bot)
    assert "Назначение" in last.text
    assert last.reply_markup is not None
    bot.reset_mock()

    # Purpose → confirmation
    await dp.feed_update(
        bot, make_callback_update(TransferPurposeCallback(value="Аванс").pack(), user)
    )
    last = get_last_send_message(bot)
    assert "600" in last.text
    assert "Наличные" in last.text
    assert "Аванс" in last.text
    assert "ул. Ленина, 10" in last.text
    assert last.reply_markup is not None


async def test_transfer_confirm_writes_to_sheets(
    dp: Dispatcher,
    bot: AsyncMock,
    transfer_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Confirming a transfer calls record_transfer and shows success."""
    await _navigate_to_confirmation(dp, bot, user)

    transfer_service.record_transfer.return_value = 600000.0
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    transfer_service.record_transfer.assert_awaited_once()
    kwargs = transfer_service.record_transfer.call_args.kwargs
    assert kwargs["spreadsheet_id"] == project.spreadsheet_id
    assert kwargs["amount"] == 600000.0
    assert kwargs["payment_method"] == "Наличные"
    assert kwargs["purpose"] == "Аванс"

    last = get_last_send_message(bot)
    assert "Перевод записан" in last.text
    assert "600" in last.text
    assert "Остаток" in last.text


async def test_transfer_cancel(
    dp: Dispatcher,
    bot: AsyncMock,
    transfer_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Cancel at confirmation step."""
    await _navigate_to_confirmation(dp, bot, user, payment_method="СБП", purpose="Работа")

    cb_update = make_callback_update(ConfirmCallback(action="no").pack(), user)
    await dp.feed_update(bot, cb_update)

    transfer_service.record_transfer.assert_not_awaited()
    last = get_last_send_message(bot)
    assert "отменён" in last.text.lower()


# ------------------------------------------------------------------
# Corner: invalid amount
# ------------------------------------------------------------------


async def test_transfer_invalid_amount(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Non-numeric amount input should ask again."""
    await dp.feed_update(bot, make_message_update("/transfer", user))
    bot.reset_mock()

    # Send invalid text
    await dp.feed_update(bot, make_message_update("abc", user))

    last = get_last_send_message(bot)
    assert "корректную сумму" in last.text.lower()

    # Now send valid amount — should proceed
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("50000", user))

    last = get_last_send_message(bot)
    assert "Способ оплаты" in last.text


async def test_transfer_negative_amount(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Negative amount should be rejected."""
    await dp.feed_update(bot, make_message_update("/transfer", user))
    bot.reset_mock()

    await dp.feed_update(bot, make_message_update("-500", user))

    last = get_last_send_message(bot)
    assert "корректную сумму" in last.text.lower()


# ------------------------------------------------------------------
# Corner: no active project
# ------------------------------------------------------------------


async def test_transfer_no_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """/transfer without active project → suggest project selection."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]

    update = make_message_update("/transfer", user)
    await dp.feed_update(bot, update)

    last = get_last_send_message(bot)
    assert "выберите объект" in last.text.lower()
    assert last.reply_markup is not None


async def test_transfer_no_active_project_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """/transfer without active project + no projects → suggest /new."""
    project_repo.list_active.return_value = []

    update = make_message_update("/transfer", user)
    await dp.feed_update(bot, update)

    last = get_last_send_message(bot)
    assert "/new" in last.text


# ------------------------------------------------------------------
# Corner: button entry
# ------------------------------------------------------------------


async def test_transfer_via_button(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """'💸 Перевод' button should start the transfer flow."""
    update = make_message_update("💸 Перевод", user)
    await dp.feed_update(bot, update)

    last = get_last_send_message(bot)
    assert "ул. Ленина, 10" in last.text
    assert "сумму" in last.text.lower()


# ------------------------------------------------------------------
# Error: Sheets API failure
# ------------------------------------------------------------------


async def test_transfer_sheets_error(
    dp: Dispatcher,
    bot: AsyncMock,
    transfer_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Sheets API error at confirmation should show error message."""
    await _navigate_to_confirmation(
        dp, bot, user, amount="300000", payment_method="Карта", purpose="Материалы"
    )

    transfer_service.record_transfer.side_effect = GoogleAPIError(
        "Sheets API error", status_code=500
    )
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    last = get_last_send_message(bot)
    assert "Не удалось" in last.text

    # FSM should be cleared
    state = dp.fsm.get_context(bot, user.id, user.id)
    assert await state.get_state() is None


# ------------------------------------------------------------------
# Corner: balance not available
# ------------------------------------------------------------------


async def test_transfer_no_balance_returned(
    dp: Dispatcher,
    bot: AsyncMock,
    transfer_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """When service returns None balance, message should not include balance."""
    await _navigate_to_confirmation(
        dp, bot, user, amount="200000", payment_method="СБП", purpose="Другое"
    )

    transfer_service.record_transfer.return_value = None
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    last = get_last_send_message(bot)
    assert "Перевод записан" in last.text
    assert "Остаток" not in last.text
