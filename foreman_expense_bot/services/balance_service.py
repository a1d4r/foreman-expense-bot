"""Balance service: read financial summary from Google Sheets."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import logfire

from foreman_expense_bot.services.sheets.client import SheetsClient

_SUMMARY_RANGE = "Сводка!B3:C13"
_CATEGORIES = ["Материалы", "Работа", "Доставка", "Прочее"]


@dataclass(frozen=True, slots=True)
class CategoryBreakdown:
    """Single expense category with amount and percentage."""

    category: str
    amount: Decimal
    percent: float


@dataclass(frozen=True, slots=True)
class ProjectBalance:
    """Structured financial summary of a project."""

    transferred: Decimal
    spent: Decimal
    balance: Decimal
    categories: list[CategoryBreakdown]


class BalanceService:
    """Reads and parses the summary sheet into structured balance data."""

    def __init__(self, sheets_client: SheetsClient) -> None:
        self._sheets_client = sheets_client

    async def get_balance(self, *, spreadsheet_id: str) -> ProjectBalance:
        """Read summary sheet and return structured balance data.

        Raises on Sheets API errors — callers decide how to handle.
        """
        with logfire.span("Getting balance", spreadsheet_id=spreadsheet_id):
            values = await self._sheets_client.get_values(spreadsheet_id, _SUMMARY_RANGE)

            transferred = _parse_decimal(values, row=0, col=0)
            spent = _parse_decimal(values, row=1, col=0)
            balance = _parse_decimal(values, row=2, col=0)

            # Rows 10-13 in sheet → indices 7-10 in the B3:C13 slice
            categories = [
                CategoryBreakdown(
                    category=name,
                    amount=_parse_decimal(values, row=7 + i, col=0),
                    percent=_parse_float(values, row=7 + i, col=1),
                )
                for i, name in enumerate(_CATEGORIES)
            ]

            return ProjectBalance(
                transferred=transferred, spent=spent, balance=balance, categories=categories
            )


def _cell(values: list[list[object]], row: int, col: int) -> object | None:
    """Safely extract a cell value from a 2D list."""
    if row < len(values) and col < len(values[row]):
        return values[row][col]
    return None


def _parse_decimal(values: list[list[object]], *, row: int, col: int) -> Decimal:
    """Parse a cell value as Decimal, defaulting to zero."""
    raw = _cell(values, row, col)
    if raw is None:
        return Decimal(0)
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return Decimal(0)


def _parse_float(values: list[list[object]], *, row: int, col: int) -> float:
    """Parse a cell value as float, defaulting to zero."""
    raw = _cell(values, row, col)
    if raw is None:
        return 0.0
    try:
        return float(str(raw))
    except (ValueError, TypeError):
        return 0.0
