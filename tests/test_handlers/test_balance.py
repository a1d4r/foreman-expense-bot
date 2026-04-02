"""Tests for /balance handler."""

from decimal import Decimal
from unittest.mock import AsyncMock

from aiogram import Dispatcher

from foreman_expense_bot.bot.keyboards.main_menu import BTN_BALANCE
from foreman_expense_bot.services.balance_service import CategoryBreakdown, ProjectBalance
from foreman_expense_bot.services.google_errors import GoogleAPIError
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    get_single_send_message,
    make_message_update,
    make_project,
    make_user,
)

_FULL_BALANCE = ProjectBalance(
    transferred=Decimal(150000),
    spent=Decimal(95000),
    balance=Decimal(55000),
    categories=[
        CategoryBreakdown(category="Материалы", amount=Decimal(50000), percent=52.6),
        CategoryBreakdown(category="Работа", amount=Decimal(30000), percent=31.6),
        CategoryBreakdown(category="Доставка", amount=Decimal(10000), percent=10.5),
        CategoryBreakdown(category="Прочее", amount=Decimal(5000), percent=5.3),
    ],
)

_ZERO_BALANCE = ProjectBalance(
    transferred=Decimal(0),
    spent=Decimal(0),
    balance=Decimal(0),
    categories=[
        CategoryBreakdown(category="Материалы", amount=Decimal(0), percent=0.0),
        CategoryBreakdown(category="Работа", amount=Decimal(0), percent=0.0),
        CategoryBreakdown(category="Доставка", amount=Decimal(0), percent=0.0),
        CategoryBreakdown(category="Прочее", amount=Decimal(0), percent=0.0),
    ],
)


async def _set_active_project(dp: Dispatcher, bot: AsyncMock, project_id: str) -> None:
    """Set active_project_id in FSM state for the foreman user."""
    user = make_user(FOREMAN_ID)
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=project_id)


# ------------------------------------------------------------------
# Happy path
# ------------------------------------------------------------------


async def test_balance_shows_full_summary(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, balance_service: AsyncMock
) -> None:
    """/balance shows totals and category breakdown."""
    project = make_project("ул. Ленина, 10", client_name="Иванов И.И.")
    project_repo.get_by_id.return_value = project
    await _set_active_project(dp, bot, str(project.id))
    bot.reset_mock()

    balance_service.get_balance.return_value = _FULL_BALANCE

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Баланс: ул. Ленина, 10" in msg.text
    assert "Иванов И.И." in msg.text
    assert "Таблица" in msg.text
    assert "150000 ₽" in msg.text
    assert "95000 ₽" in msg.text
    assert "55000 ₽" in msg.text
    assert "Материалы: 50000 ₽ (52.6%)" in msg.text
    assert "Работа: 30000 ₽ (31.6%)" in msg.text
    assert "Доставка: 10000 ₽ (10.5%)" in msg.text
    assert "Прочее: 5000 ₽ (5.3%)" in msg.text


async def test_balance_via_button(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, balance_service: AsyncMock
) -> None:
    """The reply keyboard button triggers the same handler."""
    project = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = project
    await _set_active_project(dp, bot, str(project.id))
    bot.reset_mock()

    balance_service.get_balance.return_value = _ZERO_BALANCE

    update = make_message_update(BTN_BALANCE, make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Баланс" in msg.text


# ------------------------------------------------------------------
# Corner cases
# ------------------------------------------------------------------


async def test_balance_empty_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, balance_service: AsyncMock
) -> None:
    """Empty project (no expenses/transfers) shows zeros."""
    project = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = project
    await _set_active_project(dp, bot, str(project.id))
    bot.reset_mock()

    balance_service.get_balance.return_value = _ZERO_BALANCE

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "0 ₽" in msg.text
    assert "Материалы: 0 ₽ (0%)" in msg.text


async def test_balance_no_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """/balance without active project → suggest project selection."""
    project_repo.list_active.return_value = []

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "/new" in msg.text


async def test_balance_no_active_project_with_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """/balance without active project + projects exist → inline keyboard."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "выберите объект" in msg.text.lower()
    assert msg.reply_markup is not None


async def test_balance_without_client_name(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, balance_service: AsyncMock
) -> None:
    """Balance without client_name does not show client line."""
    project = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = project
    await _set_active_project(dp, bot, str(project.id))
    bot.reset_mock()

    balance_service.get_balance.return_value = _ZERO_BALANCE

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Заказчик" not in msg.text


# ------------------------------------------------------------------
# Error cases
# ------------------------------------------------------------------


async def test_balance_sheets_error(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, balance_service: AsyncMock
) -> None:
    """Service error shows a warning message."""
    project = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = project
    await _set_active_project(dp, bot, str(project.id))
    bot.reset_mock()

    balance_service.get_balance.side_effect = GoogleAPIError("API error", status_code=500)

    update = make_message_update("/balance", make_user(FOREMAN_ID))
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "Не удалось загрузить баланс" in msg.text
    assert "ул. Ленина, 10" in msg.text
