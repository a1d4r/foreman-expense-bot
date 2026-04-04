"""Tests for expense recording handlers."""

import contextlib
import io
import uuid

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from aiogram import Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, User

from foreman_expense_bot.bot.keyboards.inline import ConfirmCallback
from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.llm.schemas import ReceiptItem, ReceiptResult, TextExpenseResult
from tests.test_handlers.conftest import (
    FOREMAN_ID,
    HELPER_ID,
    get_all_send_messages,
    get_last_send_message,
    get_single_send_message,
    make_callback_update,
    make_document_update,
    make_message_update,
    make_photo_update,
    make_project,
    make_user,
)

# ------------------------------------------------------------------
# Shared fixtures for expense tests
# ------------------------------------------------------------------


@pytest.fixture
def project(project_repo: AsyncMock):
    """Create a project and wire project_repo.get_by_id to return it."""
    p = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = p
    return p


@pytest.fixture
def user() -> User:
    return make_user(FOREMAN_ID)


@pytest_asyncio.fixture
async def fsm_with_project(dp: Dispatcher, bot: AsyncMock, project, user: User) -> FSMContext:
    """Return FSM context with active_project_id set."""
    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(project.id))
    return state


async def _send_expense_text(
    dp: Dispatcher, bot: AsyncMock, user: User, text: str, parsed: TextExpenseResult
) -> None:
    """Send a text message with LLM agent mocked to return *parsed*."""
    mock_result = AsyncMock()
    mock_result.output = parsed
    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        mock_agent.run = AsyncMock(return_value=mock_result)
        update = make_message_update(text, user)
        await dp.feed_update(bot, update)


# ------------------------------------------------------------------
# Happy path: text expense parsed and confirmed
# ------------------------------------------------------------------


async def test_text_expense_happy_path(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """'ламинат 85000' → LLM parse → confirmation → write to Sheets."""
    parsed = TextExpenseResult(description="Ламинат", amount=85000, category="Материалы", notes="")
    await _send_expense_text(dp, bot, user, "ламинат 85000", parsed)

    msgs = get_all_send_messages(bot)
    assert any("Распознаю расход" in m.text for m in msgs)
    assert "Ламинат" in msgs[-1].text
    assert "85000" in msgs[-1].text or "85 000" in msgs[-1].text
    assert "Материалы" in msgs[-1].text
    assert msgs[-1].reply_markup is not None

    # Confirm
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_text_expense.assert_awaited_once()
    kwargs = expense_service.record_text_expense.call_args.kwargs
    assert kwargs["spreadsheet_id"] == project.spreadsheet_id
    assert kwargs["result"].description == "Ламинат"
    assert kwargs["result"].amount == 85000
    assert kwargs["recorder_name"] == "Test"
    assert "Расход записан" in get_last_send_message(bot).text


async def test_text_expense_work_category(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """'демонтаж стен 45т' → amount=45000, category=Работа."""
    parsed = TextExpenseResult(
        description="Демонтаж стен", amount=45000, category="Работа", notes=""
    )
    await _send_expense_text(dp, bot, user, "демонтаж стен 45т", parsed)

    confirm_msg = get_last_send_message(bot)
    assert "Демонтаж стен" in confirm_msg.text
    assert "Работа" in confirm_msg.text

    # Confirm
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    kwargs = expense_service.record_text_expense.call_args.kwargs
    assert kwargs["result"].amount == 45000
    assert kwargs["result"].category == "Работа"


# ------------------------------------------------------------------
# Corner: no amount → ask for clarification
# ------------------------------------------------------------------


async def test_text_expense_no_amount(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Text without amount → bot asks for amount → user provides → confirmed."""
    parsed = TextExpenseResult(
        description="Ламинат дубовый", amount=None, category="Материалы", notes=""
    )
    await _send_expense_text(dp, bot, user, "ламинат дубовый", parsed)

    assert "сумму" in get_last_send_message(bot).text.lower()

    # User enters amount
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("85000", user))

    confirm_msg = get_last_send_message(bot)
    assert "85000" in confirm_msg.text or "85 000" in confirm_msg.text
    assert "Ламинат дубовый" in confirm_msg.text
    assert confirm_msg.reply_markup is not None

    # Confirm
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_text_expense.assert_awaited_once()
    assert expense_service.record_text_expense.call_args.kwargs["result"].amount == 85000


# ------------------------------------------------------------------
# Corner: no active project
# ------------------------------------------------------------------


async def test_text_expense_no_active_project_with_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """Text expense without active project + projects exist → inline keyboard."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]

    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        await dp.feed_update(bot, make_message_update("ламинат 85000", user))
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "выберите объект" in last_msg.text.lower()
    assert isinstance(last_msg.reply_markup, InlineKeyboardMarkup)
    # Inline keyboard contains the project address
    buttons = last_msg.reply_markup.inline_keyboard
    assert any(p.address in btn.text for row in buttons for btn in row)


async def test_text_expense_no_active_project_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """Text expense without active project + no projects → suggest /new."""
    project_repo.list_active.return_value = []

    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        await dp.feed_update(bot, make_message_update("ламинат 85000", user))
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "/new" in last_msg.text


async def test_text_expense_deleted_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """active_project_id points to a deleted project → suggest selection."""
    project_repo.get_by_id.return_value = None
    p = make_project("ул. Пушкина, 5")
    project_repo.list_active.return_value = [p]

    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id=str(uuid.uuid4()))

    await dp.feed_update(bot, make_message_update("ламинат 85000", user))

    last_msg = get_last_send_message(bot)
    assert "выберите объект" in last_msg.text.lower()
    assert last_msg.reply_markup is not None


async def test_text_expense_invalid_uuid_in_state(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """active_project_id is not a valid UUID → suggest selection."""
    project_repo.list_active.return_value = []

    state = dp.fsm.get_context(bot, user.id, user.id)
    await state.update_data(active_project_id="not-a-uuid")

    await dp.feed_update(bot, make_message_update("ламинат 85000", user))

    last_msg = get_last_send_message(bot)
    assert "/new" in last_msg.text


# ------------------------------------------------------------------
# Cancel expense
# ------------------------------------------------------------------


async def test_text_expense_cancel(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """User cancels after confirmation prompt → no write to Sheets."""
    parsed = TextExpenseResult(description="Клей", amount=500, category="Материалы", notes="")
    await _send_expense_text(dp, bot, user, "клей 500", parsed)

    # Cancel
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="no").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_text_expense.assert_not_awaited()
    assert "отменён" in get_last_send_message(bot).text.lower()

    # FSM should be cleared but active_project_id preserved
    fsm_data = await fsm_with_project.get_data()
    assert fsm_data.get("active_project_id") == str(project.id)
    assert "expense_description" not in fsm_data


# ------------------------------------------------------------------
# Error: LLM API failure
# ------------------------------------------------------------------


async def test_text_expense_llm_error(
    dp: Dispatcher,
    bot: AsyncMock,
    project_repo: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """LLM API error → user-friendly error message."""
    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        mock_agent.run = AsyncMock(side_effect=RuntimeError("LLM API timeout"))
        await dp.feed_update(bot, make_message_update("ламинат 85000", user))

    last_msg = get_last_send_message(bot)
    assert "не удалось" in last_msg.text.lower() or "распознать" in last_msg.text.lower()


# ------------------------------------------------------------------
# Error: Sheets API failure on confirm
# ------------------------------------------------------------------


async def test_text_expense_sheets_error_on_confirm(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Sheets API error on confirmation → error message, FSM cleared."""
    parsed = TextExpenseResult(description="Краска", amount=3000, category="Материалы", notes="")
    await _send_expense_text(dp, bot, user, "краска 3000", parsed)

    # Confirm — but Sheets fails
    bot.reset_mock()
    expense_service.record_text_expense.side_effect = GoogleAPIError(
        "Sheets API error", status_code=500
    )
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    assert "не удалось" in get_last_send_message(bot).text.lower()

    # FSM should be cleared but active_project_id preserved
    fsm_data = await fsm_with_project.get_data()
    assert fsm_data.get("active_project_id") == str(project.id)
    assert "expense_description" not in fsm_data


# ------------------------------------------------------------------
# "🧾 Расход" button → hint message
# ------------------------------------------------------------------


async def test_expense_button_no_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """Pressing '🧾 Расход' without active project suggests project selection."""
    project_repo.list_active.return_value = []
    await dp.feed_update(bot, make_message_update("🧾 Расход", user))

    last_msg = get_last_send_message(bot)
    assert "нет активных" in last_msg.text.lower()


async def test_expense_button_hint_with_project(
    dp: Dispatcher, bot: AsyncMock, user: User, fsm_with_project: FSMContext
) -> None:
    """Pressing '🧾 Расход' with active project shows a hint."""
    await dp.feed_update(bot, make_message_update("🧾 Расход", user))

    last_msg = get_last_send_message(bot)
    assert "расход" in last_msg.text.lower()
    assert "например" in last_msg.text.lower()


# ------------------------------------------------------------------
# Menu buttons are NOT treated as expenses
# ------------------------------------------------------------------


@pytest.mark.parametrize("button_text", ["📊 Баланс", "💸 Перевод", "🏗 Объекты"])
async def test_menu_buttons_not_treated_as_expense(
    dp: Dispatcher,
    bot: AsyncMock,
    project_repo: AsyncMock,
    user: User,
    project,
    fsm_with_project,
    button_text: str,
) -> None:
    """Menu buttons are handled by their own routers, not as expenses."""
    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        await dp.feed_update(bot, make_message_update(button_text, user))
        mock_agent.run.assert_not_called()


# ------------------------------------------------------------------
# Invalid / negative / zero amount input
# ------------------------------------------------------------------


async def test_amount_input_invalid_text(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Non-numeric amount input → retry prompt."""
    parsed = TextExpenseResult(description="Ламинат", amount=None, category="Материалы", notes="")
    await _send_expense_text(dp, bot, user, "ламинат", parsed)

    # Enter invalid text
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("абв", user))

    last_msg = get_last_send_message(bot)
    assert "корректную" in last_msg.text.lower() or "сумму" in last_msg.text.lower()

    # Enter valid amount → should work
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("85000", user))

    confirm_msg = get_last_send_message(bot)
    assert "Ламинат" in confirm_msg.text
    assert confirm_msg.reply_markup is not None


@pytest.mark.parametrize("value", ["-100", "0", "-0.5"])
async def test_amount_input_negative_or_zero(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext, value: str
) -> None:
    """Negative and zero amounts are rejected."""
    parsed = TextExpenseResult(description="Тест", amount=None, category="Прочее", notes="")
    await _send_expense_text(dp, bot, user, "тест", parsed)

    bot.reset_mock()
    await dp.feed_update(bot, make_message_update(value, user))

    last_msg = get_last_send_message(bot)
    assert "корректную" in last_msg.text.lower() or "больше 0" in last_msg.text.lower()


# ==================================================================
# Photo receipt expense tests
# ==================================================================

SAMPLE_RECEIPT = ReceiptResult(
    store="Леруа Мерлен",
    description="Леруа Мерлен - сантехника",
    date=date(2026, 3, 15),
    total=15230,
    category="Материалы",
    items=[
        ReceiptItem(name="Смеситель", quantity=1, unit_price=8990, total_price=8990),
        ReceiptItem(name="Шланг гибкий", quantity=2, unit_price=3120, total_price=6240),
    ],
    confidence=92,
)

FAKE_PHOTO_BYTES = b"\xff\xd8\xff\xe0fake-jpeg-data"


def _mock_bot_download(data: bytes = FAKE_PHOTO_BYTES) -> AsyncMock:
    """Create a mock for bot.download that writes to the destination BytesIO."""

    async def _download(  # noqa: RUF029
        file: object, destination: io.BytesIO | None = None, **_: object
    ) -> io.BytesIO:
        if destination is not None:
            destination.write(data)
            return destination
        return io.BytesIO(data)

    return AsyncMock(side_effect=_download)


async def _send_photo(dp: Dispatcher, bot: AsyncMock, user: User, parsed: ReceiptResult) -> None:
    """Send a photo update with mocked LLM agent and bot.download."""
    mock_result = AsyncMock()
    mock_result.output = parsed

    update, _photo = make_photo_update(user)
    bot.download = _mock_bot_download()

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        mock_agent.run = AsyncMock(return_value=mock_result)
        await dp.feed_update(bot, update)


# ------------------------------------------------------------------
# Happy path: photo → receipt parsed and confirmed
# ------------------------------------------------------------------


async def test_photo_expense_happy_path(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Photo → LLM receipt parse → confirmation → Drive + Sheets write."""
    await _send_photo(dp, bot, user, SAMPLE_RECEIPT)

    msgs = get_all_send_messages(bot)
    assert any("Распознаю чек" in m.text for m in msgs)
    confirm_msg = msgs[-1]
    assert "Леруа Мерлен" in confirm_msg.text
    assert "15230" in confirm_msg.text or "15 230" in confirm_msg.text
    assert "Материалы" in confirm_msg.text
    assert "Смеситель" in confirm_msg.text
    assert "Шланг гибкий" in confirm_msg.text
    assert confirm_msg.reply_markup is not None
    # No warning for confidence >= 80
    assert "⚠️" not in confirm_msg.text

    # Confirm
    bot.reset_mock()
    bot.download = _mock_bot_download()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_awaited_once()
    kwargs = expense_service.record_receipt_expense.call_args.kwargs
    assert kwargs["spreadsheet_id"] == project.spreadsheet_id
    assert kwargs["result"].description == "Леруа Мерлен - сантехника"
    assert kwargs["result"].total == 15230
    assert kwargs["file_bytes"] == FAKE_PHOTO_BYTES
    assert kwargs["mime_type"] == "image/jpeg"
    assert kwargs["receipts_folder_id"] == project.receipts_folder_id
    assert kwargs["recorder_name"] == "Test"
    assert "Расход записан" in get_last_send_message(bot).text


# ------------------------------------------------------------------
# Corner: confidence < 80 → warning in confirmation
# ------------------------------------------------------------------


async def test_photo_expense_low_confidence(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Low confidence → warning '⚠️ Проверьте данные' in confirmation."""
    low_conf = SAMPLE_RECEIPT.model_copy(update={"confidence": 65})
    await _send_photo(dp, bot, user, low_conf)

    confirm_msg = get_last_send_message(bot)
    assert "⚠️" in confirm_msg.text
    assert "65%" in confirm_msg.text


# ------------------------------------------------------------------
# Corner: total is None → ask for amount → confirm
# ------------------------------------------------------------------


async def test_photo_expense_no_total(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Receipt with no total → ask user for amount → confirm."""
    no_total = SAMPLE_RECEIPT.model_copy(update={"total": None})
    await _send_photo(dp, bot, user, no_total)

    last_msg = get_last_send_message(bot)
    assert "сумму" in last_msg.text.lower()

    # User enters amount
    bot.reset_mock()
    await dp.feed_update(bot, make_message_update("15230", user))

    confirm_msg = get_last_send_message(bot)
    assert "15230" in confirm_msg.text or "15 230" in confirm_msg.text
    assert "Леруа Мерлен" in confirm_msg.text
    assert confirm_msg.reply_markup is not None

    # Confirm
    bot.reset_mock()
    bot.download = _mock_bot_download()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_awaited_once()
    assert expense_service.record_receipt_expense.call_args.kwargs["result"].total == 15230


# ------------------------------------------------------------------
# Error: photo download failure
# ------------------------------------------------------------------


async def test_photo_expense_download_error(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Photo download error → user-friendly error message."""
    update, _photo = make_photo_update(user)
    bot.download = AsyncMock(side_effect=RuntimeError("Network error"))

    await dp.feed_update(bot, update)

    last_msg = get_last_send_message(bot)
    assert "не удалось" in last_msg.text.lower() or "загрузить" in last_msg.text.lower()


# ------------------------------------------------------------------
# Error: LLM vision failure
# ------------------------------------------------------------------


async def test_photo_expense_llm_error(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """LLM vision error → user-friendly error message."""
    update, _photo = make_photo_update(user)
    bot.download = _mock_bot_download()

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        mock_agent.run = AsyncMock(side_effect=RuntimeError("Vision model timeout"))
        await dp.feed_update(bot, update)

    last_msg = get_last_send_message(bot)
    assert "не удалось" in last_msg.text.lower() or "распознать" in last_msg.text.lower()


# ------------------------------------------------------------------
# Cancel receipt expense
# ------------------------------------------------------------------


async def test_photo_expense_cancel(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """User cancels receipt expense → no write."""
    await _send_photo(dp, bot, user, SAMPLE_RECEIPT)

    # Cancel
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="no").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_not_awaited()
    assert "отменён" in get_last_send_message(bot).text.lower()

    # FSM should be cleared but active_project_id preserved
    fsm_data = await fsm_with_project.get_data()
    assert fsm_data.get("active_project_id") == str(project.id)
    assert "receipt_description" not in fsm_data


# ------------------------------------------------------------------
# No active project → suggest /objects
# ------------------------------------------------------------------


async def test_photo_expense_no_active_project(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """Photo without active project → suggest project selection."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]

    update, _photo = make_photo_update(user)
    bot.download = _mock_bot_download()

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        await dp.feed_update(bot, update)
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "выберите объект" in last_msg.text.lower()
    assert last_msg.reply_markup is not None


# ==================================================================
# Image sent as document (uncompressed) tests
# ==================================================================


_FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50


async def _send_document(
    dp: Dispatcher,
    bot: AsyncMock,
    user: User,
    parsed: ReceiptResult,
    mime_type: str = "image/png",
    fake_bytes: bytes = FAKE_PHOTO_BYTES,
) -> None:
    """Send a document update with mocked LLM agent and bot.download."""
    mock_result = AsyncMock()
    mock_result.output = parsed

    update, _doc = make_document_update(user, mime_type=mime_type)
    bot.download = _mock_bot_download(fake_bytes)

    with contextlib.ExitStack() as stack:
        mock_agent = stack.enter_context(
            patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent")
        )
        mock_agent.run = AsyncMock(return_value=mock_result)
        if mime_type == "application/pdf":
            mock_convert = stack.enter_context(
                patch("foreman_expense_bot.bot.handlers.expenses.pdf_to_images")
            )
            mock_convert.return_value = [(_FAKE_PNG, "image/png")]
        await dp.feed_update(bot, update)


async def test_image_document_happy_path(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """Image sent as file → LLM receipt parse → confirm → Drive + Sheets."""
    await _send_document(dp, bot, user, SAMPLE_RECEIPT, mime_type="image/png")

    msgs = get_all_send_messages(bot)
    assert any("Распознаю чек" in m.text for m in msgs)
    confirm_msg = msgs[-1]
    assert "Леруа Мерлен" in confirm_msg.text
    assert confirm_msg.reply_markup is not None

    # Confirm
    bot.reset_mock()
    bot.download = _mock_bot_download()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_awaited_once()
    kwargs = expense_service.record_receipt_expense.call_args.kwargs
    assert kwargs["mime_type"] == "image/png"
    assert kwargs["recorder_name"] == "Test"
    assert "Расход записан" in get_last_send_message(bot).text


async def test_image_document_non_image_ignored(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Non-image, non-PDF document (e.g. text/plain) is not handled."""
    update, _doc = make_document_update(user, mime_type="text/plain")
    bot.download = _mock_bot_download()

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        await dp.feed_update(bot, update)
        mock_agent.run.assert_not_called()


# ==================================================================
# PDF document expense tests
# ==================================================================

FAKE_PDF_BYTES = b"%PDF-1.4 fake-pdf-data"


async def test_pdf_expense_happy_path(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """PDF → LLM receipt parse → confirmation → Drive + Sheets write."""
    await _send_document(dp, bot, user, SAMPLE_RECEIPT, "application/pdf", FAKE_PDF_BYTES)

    msgs = get_all_send_messages(bot)
    assert any("Распознаю чек" in m.text for m in msgs)
    confirm_msg = msgs[-1]
    assert "Леруа Мерлен" in confirm_msg.text
    assert "15230" in confirm_msg.text or "15 230" in confirm_msg.text
    assert "Материалы" in confirm_msg.text
    assert confirm_msg.reply_markup is not None

    # Confirm
    bot.reset_mock()
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_awaited_once()
    kwargs = expense_service.record_receipt_expense.call_args.kwargs
    assert kwargs["spreadsheet_id"] == project.spreadsheet_id
    assert kwargs["result"].description == "Леруа Мерлен - сантехника"
    assert kwargs["result"].total == 15230
    assert kwargs["file_bytes"] == FAKE_PDF_BYTES
    assert kwargs["mime_type"] == "application/pdf"
    assert kwargs["receipts_folder_id"] == project.receipts_folder_id
    assert kwargs["recorder_name"] == "Test"
    assert "Расход записан" in get_last_send_message(bot).text


async def test_pdf_expense_no_active_project_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """PDF without active project + no projects → suggest /new."""
    project_repo.list_active.return_value = []

    update, _doc = make_document_update(user, mime_type="application/pdf")
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        await dp.feed_update(bot, update)
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "/new" in last_msg.text


async def test_pdf_expense_no_active_project_with_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock, user: User
) -> None:
    """PDF without active project + projects exist → inline keyboard."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]

    update, _doc = make_document_update(user, mime_type="application/pdf")
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)

    with patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent:
        await dp.feed_update(bot, update)
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "выберите объект" in last_msg.text.lower()
    assert last_msg.reply_markup is not None


async def test_pdf_expense_cancel(
    dp: Dispatcher,
    bot: AsyncMock,
    expense_service: AsyncMock,
    user: User,
    project,
    fsm_with_project: FSMContext,
) -> None:
    """User cancels PDF receipt expense → no write."""
    await _send_document(dp, bot, user, SAMPLE_RECEIPT, "application/pdf", FAKE_PDF_BYTES)

    # Cancel
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="no").pack(), user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_receipt_expense.assert_not_awaited()
    assert "отменён" in get_last_send_message(bot).text.lower()


async def test_pdf_expense_empty_pdf(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """Empty PDF (0 pages) → user-friendly error message."""
    update, _doc = make_document_update(user, mime_type="application/pdf")
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)

    with patch("foreman_expense_bot.bot.handlers.expenses.pdf_to_images") as mock_convert:
        mock_convert.return_value = []
        await dp.feed_update(bot, update)

    last_msg = get_last_send_message(bot)
    assert "не содержит страниц" in last_msg.text.lower()


async def test_pdf_expense_conversion_error(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """PDF conversion failure → user-friendly error message."""
    update, _doc = make_document_update(user, mime_type="application/pdf")
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)

    with patch("foreman_expense_bot.bot.handlers.expenses.pdf_to_images") as mock_convert:
        mock_convert.side_effect = RuntimeError("Corrupt PDF")
        await dp.feed_update(bot, update)

    last_msg = get_last_send_message(bot)
    assert "pdf" in last_msg.text.lower() or "не удалось" in last_msg.text.lower()


async def test_pdf_expense_agent_receives_png(
    dp: Dispatcher, bot: AsyncMock, user: User, project, fsm_with_project: FSMContext
) -> None:
    """PDF receipt: agent.run receives PNG BinaryContent, not raw PDF."""
    mock_result = AsyncMock()
    mock_result.output = SAMPLE_RECEIPT

    update, _doc = make_document_update(user, mime_type="application/pdf")
    bot.download = _mock_bot_download(FAKE_PDF_BYTES)

    with (
        patch("foreman_expense_bot.bot.handlers.expenses.receipt_agent") as mock_agent,
        patch("foreman_expense_bot.bot.handlers.expenses.pdf_to_images") as mock_convert,
    ):
        mock_convert.return_value = [(_FAKE_PNG, "image/png")]
        mock_agent.run = AsyncMock(return_value=mock_result)
        await dp.feed_update(bot, update)

        mock_convert.assert_awaited_once()
        call_args = mock_agent.run.call_args
        content_list = call_args.args[0]
        assert len(content_list) == 1
        assert content_list[0].media_type == "image/png"
        assert content_list[0].data == _FAKE_PNG


# ==================================================================
# Helper role: expense recording
# ==================================================================


async def test_helper_expense_recorded_with_helper_name(
    dp: Dispatcher, bot: AsyncMock, expense_service: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper records a text expense — recorder_name is helper's full_name, not foreman's."""
    p = make_project("ул. Ленина, 10")
    project_repo.get_by_id.return_value = p

    helper_user = User(id=HELPER_ID, is_bot=False, first_name="Иван", last_name="Помощников")
    state = dp.fsm.get_context(bot, helper_user.id, helper_user.id)
    await state.update_data(active_project_id=str(p.id))

    parsed = TextExpenseResult(description="Цемент", amount=5000, category="Материалы", notes="")
    mock_result = AsyncMock()
    mock_result.output = parsed

    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        mock_agent.run = AsyncMock(return_value=mock_result)
        await dp.feed_update(bot, make_message_update("цемент 5000", helper_user))

    msgs = get_all_send_messages(bot)
    assert any("Цемент" in m.text for m in msgs)

    # Confirm
    bot.reset_mock()
    cb_update = make_callback_update(ConfirmCallback(action="yes").pack(), helper_user)
    await dp.feed_update(bot, cb_update)

    expense_service.record_text_expense.assert_awaited_once()
    kwargs = expense_service.record_text_expense.call_args.kwargs
    assert kwargs["recorder_name"] == "Иван Помощников"
    assert "Расход записан" in get_last_send_message(bot).text


async def test_helper_no_active_project_no_projects(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper sends text with no active project + no projects → neutral message without /new."""
    project_repo.list_active.return_value = []
    helper_user = User(id=HELPER_ID, is_bot=False, first_name="Иван")

    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        await dp.feed_update(bot, make_message_update("ламинат 85000", helper_user))
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert "Нет активных объектов" in last_msg.text
    assert "/new" not in last_msg.text


async def test_helper_no_active_project_with_projects_no_new_button(
    dp: Dispatcher, bot: AsyncMock, project_repo: AsyncMock
) -> None:
    """Helper with no active project + projects exist → keyboard without 'New' button."""
    p = make_project("ул. Ленина, 10")
    project_repo.list_active.return_value = [p]
    helper_user = User(id=HELPER_ID, is_bot=False, first_name="Иван")

    with patch("foreman_expense_bot.bot.handlers.expenses.text_expense_agent") as mock_agent:
        await dp.feed_update(bot, make_message_update("ламинат 85000", helper_user))
        mock_agent.run.assert_not_called()

    last_msg = get_last_send_message(bot)
    assert isinstance(last_msg.reply_markup, InlineKeyboardMarkup)
    buttons = [btn for row in last_msg.reply_markup.inline_keyboard for btn in row]
    assert len(buttons) == 1
    assert buttons[0].text == "ул. Ленина, 10"


async def test_revoked_helper_blocked(
    dp: Dispatcher, bot: AsyncMock, helper_repo: AsyncMock
) -> None:
    """Revoked helper is blocked by auth middleware — expense not processed."""
    helper_repo.get_active_by_telegram_id.return_value = None

    revoked_user = User(id=HELPER_ID, is_bot=False, first_name="Revoked")
    update = make_message_update("цемент 5000", revoked_user)
    await dp.feed_update(bot, update)

    msg = get_single_send_message(bot)
    assert "нет доступа" in msg.text.lower()
