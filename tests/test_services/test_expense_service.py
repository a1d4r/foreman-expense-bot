"""Tests for ExpenseService."""

from typing import TYPE_CHECKING

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
import time_machine

from foreman_expense_bot.services.expense_service import EXPENSES_SHEET, ExpenseService
from foreman_expense_bot.services.llm.schemas import TextExpenseResult

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


@pytest.fixture
def sheets_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(sheets_client: AsyncMock, settings: Settings) -> ExpenseService:
    return ExpenseService(sheets_client=sheets_client, settings=settings)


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
