"""Tests for BalanceService."""

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from foreman_expense_bot.services.balance_service import BalanceService
from foreman_expense_bot.services.sheets.client import SheetsClient

SPREADSHEET_ID = "test_spreadsheet_id"


def _make_service(sheets_mock: AsyncMock) -> BalanceService:
    return BalanceService(sheets_client=sheets_mock)


async def test_full_balance() -> None:
    """Full summary data is parsed correctly into ProjectBalance."""
    sheets = AsyncMock(spec=SheetsClient)
    sheets.get_values.return_value = [
        ["150000"],  # B3 — transferred
        ["95000"],  # B4 — spent
        ["55000"],  # B5 — balance
        [],  # B6
        [],  # B7
        [],  # B8
        [],  # B9 (category header)
        ["50000", "52.6"],  # B10 — Материалы
        ["30000", "31.6"],  # B11 — Работа
        ["10000", "10.5"],  # B12 — Доставка
        ["5000", "5.3"],  # B13 — Прочее
    ]

    service = _make_service(sheets)
    bal = await service.get_balance(spreadsheet_id=SPREADSHEET_ID)

    assert bal.transferred == Decimal(150000)
    assert bal.spent == Decimal(95000)
    assert bal.balance == Decimal(55000)

    assert len(bal.categories) == 4
    assert bal.categories[0].category == "Материалы"
    assert bal.categories[0].amount == Decimal(50000)
    assert bal.categories[0].percent == 52.6
    assert bal.categories[3].category == "Прочее"
    assert bal.categories[3].amount == Decimal(5000)
    assert bal.categories[3].percent == 5.3


async def test_empty_response() -> None:
    """Empty Sheets response produces zero values."""
    sheets = AsyncMock(spec=SheetsClient)
    sheets.get_values.return_value = []

    service = _make_service(sheets)
    bal = await service.get_balance(spreadsheet_id=SPREADSHEET_ID)

    assert bal.transferred == Decimal(0)
    assert bal.spent == Decimal(0)
    assert bal.balance == Decimal(0)
    for cat in bal.categories:
        assert cat.amount == Decimal(0)
        assert cat.percent == 0.0


async def test_partial_data_totals_only() -> None:
    """Only totals present (no category rows) — categories default to zero."""
    sheets = AsyncMock(spec=SheetsClient)
    sheets.get_values.return_value = [
        ["5000"],  # B3 — transferred
        ["3000"],  # B4 — spent
        ["2000"],  # B5 — balance
    ]

    service = _make_service(sheets)
    bal = await service.get_balance(spreadsheet_id=SPREADSHEET_ID)

    assert bal.transferred == Decimal(5000)
    assert bal.spent == Decimal(3000)
    assert bal.balance == Decimal(2000)
    for cat in bal.categories:
        assert cat.amount == Decimal(0)
        assert cat.percent == 0.0


async def test_decimal_values() -> None:
    """Decimal amounts are parsed correctly (not truncated to int)."""
    sheets = AsyncMock(spec=SheetsClient)
    sheets.get_values.return_value = [["1500.50"], ["999.99"], ["500.51"]]

    service = _make_service(sheets)
    bal = await service.get_balance(spreadsheet_id=SPREADSHEET_ID)

    assert bal.transferred == Decimal("1500.50")
    assert bal.spent == Decimal("999.99")
    assert bal.balance == Decimal("500.51")


async def test_sheets_error_propagates() -> None:
    """Sheets API errors propagate to callers (not caught by service)."""
    sheets = AsyncMock(spec=SheetsClient)
    sheets.get_values.side_effect = RuntimeError("API error")

    service = _make_service(sheets)

    with pytest.raises(RuntimeError, match="API error"):
        await service.get_balance(spreadsheet_id=SPREADSHEET_ID)
