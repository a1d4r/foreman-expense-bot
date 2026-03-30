"""Tests for ExpenseService."""

from typing import TYPE_CHECKING

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
import time_machine

from foreman_expense_bot.services.expense_service import EXPENSES_SHEET, ExpenseService
from foreman_expense_bot.services.llm.schemas import ReceiptItem, ReceiptResult, TextExpenseResult
from foreman_expense_bot.services.storage.drive import DriveFileResult

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


@pytest.fixture
def sheets_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def drive_client() -> AsyncMock:
    mock = AsyncMock()
    mock.upload_file.return_value = DriveFileResult(
        id="drive_file_123",
        name="receipt.jpg",
        webViewLink="https://drive.google.com/file/d/drive_file_123/view",
    )
    return mock


@pytest.fixture
def service(
    sheets_client: AsyncMock, drive_client: AsyncMock, settings: Settings
) -> ExpenseService:
    return ExpenseService(
        sheets_client=sheets_client, drive_client=drive_client, settings=settings
    )


@time_machine.travel(datetime(2026, 3, 30, 12, tzinfo=UTC))
async def test_record_text_expense_happy(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """Happy path: writes correct row to Sheets."""
    result = TextExpenseResult(
        description="Ламинат", amount=85000, category="Материалы", notes="8мм, дуб"
    )

    await service.record_text_expense(
        spreadsheet_id="sheet_abc", result=result, recorder_name="Иван Петров"
    )

    sheets_client.append_row.assert_awaited_once_with(
        "sheet_abc",
        EXPENSES_SHEET,
        ["30.03.2026", "Материалы", "Ламинат", 85000, "—", "Иван Петров", "8мм, дуб"],
    )


async def test_record_text_expense_no_notes(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """Notes default to empty string when not provided."""
    result = TextExpenseResult(description="Демонтаж стен", amount=45000, category="Работа")

    await service.record_text_expense(
        spreadsheet_id="sheet_xyz", result=result, recorder_name="Тест"
    )

    row = sheets_client.append_row.call_args.args[2]
    assert row[1] == "Работа"
    assert row[2] == "Демонтаж стен"
    assert row[3] == 45000
    assert row[4] == "—"
    assert row[6] == ""


async def test_record_text_expense_decimal_amount(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """Decimal amounts are passed through without rounding."""
    result = TextExpenseResult(description="Саморезы", amount=199.50, category="Материалы")

    await service.record_text_expense(
        spreadsheet_id="sheet_dec", result=result, recorder_name="Тест"
    )

    row = sheets_client.append_row.call_args.args[2]
    assert row[3] == 199.50


async def test_record_text_expense_sheets_error(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """Sheets API error propagates to caller."""
    sheets_client.append_row.side_effect = RuntimeError("Sheets API error")

    result = TextExpenseResult(description="Клей", amount=500, category="Материалы")

    with pytest.raises(RuntimeError, match="Sheets API error"):
        await service.record_text_expense(
            spreadsheet_id="sheet_err", result=result, recorder_name="Тест"
        )


@time_machine.travel(datetime(2026, 1, 5, 12, tzinfo=UTC))
async def test_record_text_expense_date_format(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """Date is formatted as dd.mm.yyyy."""
    result = TextExpenseResult(description="Тест", amount=100, category="Прочее")

    await service.record_text_expense(
        spreadsheet_id="sheet_date", result=result, recorder_name="Тест"
    )

    row = sheets_client.append_row.call_args.args[2]
    assert row[0] == "05.01.2026"


@time_machine.travel(datetime(2026, 3, 30, 22, 30, tzinfo=UTC))
async def test_record_text_expense_moscow_timezone(
    service: ExpenseService, sheets_client: AsyncMock
) -> None:
    """UTC 22:30 is already 2026-03-31 01:30 in Moscow (UTC+3)."""
    result = TextExpenseResult(description="Ночная закупка", amount=500, category="Материалы")

    await service.record_text_expense(
        spreadsheet_id="sheet_tz", result=result, recorder_name="Тест"
    )

    row = sheets_client.append_row.call_args.args[2]
    assert row[0] == "31.03.2026"


# ==================================================================
# record_receipt_expense tests
# ==================================================================

SAMPLE_RECEIPT = ReceiptResult(
    store="Леруа Мерлен",
    description="Леруа Мерлен - сантехника",
    date=None,
    total=15230,
    category="Материалы",
    items=[
        ReceiptItem(name="Смеситель", quantity=1, unit_price=8990, total_price=8990),
        ReceiptItem(name="Шланг гибкий", quantity=2, unit_price=3120, total_price=6240),
    ],
    confidence=92,
)

FAKE_PHOTO = b"\xff\xd8\xff\xe0fake-jpeg"


@time_machine.travel(datetime(2026, 3, 30, 12, tzinfo=UTC))
async def test_record_receipt_expense_happy(
    service: ExpenseService, sheets_client: AsyncMock, drive_client: AsyncMock
) -> None:
    """Happy path: uploads to Drive and writes row with HYPERLINK."""
    await service.record_receipt_expense(
        spreadsheet_id="sheet_rcpt",
        result=SAMPLE_RECEIPT,
        photo_bytes=FAKE_PHOTO,
        mime_type="image/jpeg",
        receipts_folder_id="folder_rcpt",
        recorder_name="Иван",
    )

    drive_client.upload_file.assert_awaited_once()
    upload_kwargs = drive_client.upload_file.call_args
    assert upload_kwargs.args[0] == FAKE_PHOTO
    assert upload_kwargs.args[2] == "image/jpeg"
    assert upload_kwargs.args[3] == "folder_rcpt"
    assert upload_kwargs.args[1].startswith("2026-03-30_")
    assert upload_kwargs.args[1].endswith(".jpg")

    sheets_client.append_row.assert_awaited_once()
    row = sheets_client.append_row.call_args.args[2]
    assert row[0] == "30.03.2026"
    assert row[1] == "Материалы"
    assert row[2] == "Леруа Мерлен - сантехника"
    assert row[3] == 15230
    assert "HYPERLINK" in str(row[4])
    assert "drive_file_123" in str(row[4])
    assert row[5] == "Иван"
    assert "Смеситель" in row[6]
    assert "Шланг гибкий" in row[6]


@time_machine.travel(datetime(2026, 3, 30, 12, tzinfo=UTC))
async def test_record_receipt_expense_low_confidence_note(
    service: ExpenseService, sheets_client: AsyncMock, drive_client: AsyncMock
) -> None:
    """Low confidence adds warning to notes."""
    low_conf = SAMPLE_RECEIPT.model_copy(update={"confidence": 50})
    await service.record_receipt_expense(
        spreadsheet_id="sheet_low",
        result=low_conf,
        photo_bytes=FAKE_PHOTO,
        mime_type="image/jpeg",
        receipts_folder_id="folder_rcpt",
        recorder_name="Тест",
    )

    row = sheets_client.append_row.call_args.args[2]
    assert "⚠️" in row[6]
    assert "50%" in row[6]


@time_machine.travel(datetime(2026, 3, 30, 12, tzinfo=UTC))
async def test_record_receipt_expense_no_items(
    service: ExpenseService, sheets_client: AsyncMock, drive_client: AsyncMock
) -> None:
    """Receipt with no items → notes may be empty or just confidence warning."""
    no_items = SAMPLE_RECEIPT.model_copy(update={"items": []})
    await service.record_receipt_expense(
        spreadsheet_id="sheet_noitems",
        result=no_items,
        photo_bytes=FAKE_PHOTO,
        mime_type="image/jpeg",
        receipts_folder_id="folder_rcpt",
        recorder_name="Тест",
    )

    row = sheets_client.append_row.call_args.args[2]
    # No items and high confidence → empty notes
    assert row[6] == ""


async def test_record_receipt_expense_drive_error(
    service: ExpenseService, drive_client: AsyncMock
) -> None:
    """Drive upload error propagates to caller."""
    drive_client.upload_file.side_effect = RuntimeError("Drive API error")

    with pytest.raises(RuntimeError, match="Drive API error"):
        await service.record_receipt_expense(
            spreadsheet_id="sheet_err",
            result=SAMPLE_RECEIPT,
            photo_bytes=FAKE_PHOTO,
            mime_type="image/jpeg",
            receipts_folder_id="folder_err",
            recorder_name="Тест",
        )
