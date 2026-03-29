"""Spreadsheet template: creates a project spreadsheet with 3 sheets, headers, and formulas."""

from typing import TYPE_CHECKING, Any

from dataclasses import dataclass

if TYPE_CHECKING:
    from foreman_expense_bot.services.sheets.client import SheetsClient

SHEET_NAMES = ["Расходы", "Переводы", "Сводка"]

EXPENSES_HEADERS = [
    "Дата",
    "Категория",
    "Поставщик/Описание",
    "Сумма",
    "Чек",
    "Кто внёс",
    "Примечание",
]

TRANSFERS_HEADERS = [
    "Дата",
    "Сумма перевода",
    "Способ оплаты",
    "Назначение",
    "Остаток у прораба",
    "Примечание",
]


@dataclass(frozen=True, slots=True)
class SpreadsheetInfo:
    """Identifiers returned after spreadsheet creation."""

    spreadsheet_id: str
    spreadsheet_url: str


def _build_summary_data() -> list[list[str]]:
    """Build the 13-row content for the Сводка sheet (labels + formulas)."""
    return [
        ["Финансовая сводка"],  # row 1
        [],  # row 2
        ["Всего переведено", "=SUM('Переводы'!B:B)"],  # row 3
        ["Всего потрачено", "=SUM('Расходы'!D:D)"],  # row 4
        ["Остаток", "=B3-B4"],  # row 5
        [],  # row 6
        [],  # row 7
        [],  # row 8
        ["Категория", "Сумма", "%"],  # row 9
        [
            "Материалы",
            "=SUMIF('Расходы'!B:B,\"Материалы\",'Расходы'!D:D)",
            "=IF(B4=0,0,B10/B4*100)",
        ],  # row 10
        [
            "Работа",
            "=SUMIF('Расходы'!B:B,\"Работа\",'Расходы'!D:D)",
            "=IF(B4=0,0,B11/B4*100)",
        ],  # row 11
        [
            "Доставка",
            "=SUMIF('Расходы'!B:B,\"Доставка\",'Расходы'!D:D)",
            "=IF(B4=0,0,B12/B4*100)",
        ],  # row 12
        [
            "Прочее",
            "=SUMIF('Расходы'!B:B,\"Прочее\",'Расходы'!D:D)",
            "=IF(B4=0,0,B13/B4*100)",
        ],  # row 13
    ]


def _bold_row_request(sheet_id: int, row: int, col_count: int) -> dict[str, Any]:
    """repeatCell request to bold an entire row."""
    return {
        "repeatCell": {
            "range": {
                "sheetId": sheet_id,
                "startRowIndex": row,
                "endRowIndex": row + 1,
                "startColumnIndex": 0,
                "endColumnIndex": col_count,
            },
            "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
            "fields": "userEnteredFormat.textFormat.bold",
        }
    }


def _date_column_request(sheet_id: int) -> dict[str, Any]:
    """repeatCell request to format column A (rows 1+) as dd.mm.yyyy date."""
    return {
        "repeatCell": {
            "range": {
                "sheetId": sheet_id,
                "startRowIndex": 1,
                "startColumnIndex": 0,
                "endColumnIndex": 1,
            },
            "cell": {
                "userEnteredFormat": {"numberFormat": {"type": "DATE", "pattern": "dd.mm.yyyy"}}
            },
            "fields": "userEnteredFormat.numberFormat",
        }
    }


def _freeze_row_request(sheet_id: int) -> dict[str, Any]:
    """updateSheetProperties request to freeze the first row."""
    return {
        "updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
            "fields": "gridProperties.frozenRowCount",
        }
    }


def _column_widths_request(sheet_id: int, widths: list[int]) -> list[dict[str, Any]]:
    """updateDimensionProperties requests to set column widths in pixels."""
    return [
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": i,
                    "endIndex": i + 1,
                },
                "properties": {"pixelSize": w},
                "fields": "pixelSize",
            }
        }
        for i, w in enumerate(widths)
    ]


# Column widths in pixels, tuned for typical content.
#                       A(Дата) B(Кат)  C(Описание) D(Сумма) E(Чек)  F(Кто)  G(Прим)
_EXPENSES_COL_WIDTHS = [110, 120, 220, 100, 200, 120, 160]
#                        A(Дата) B(Сумма) C(Способ) D(Назн)  E(Остаток) F(Прим)
_TRANSFERS_COL_WIDTHS = [110, 130, 140, 140, 160, 160]
#                       A(Лейбл) B(Сумма) C(%)
_SUMMARY_COL_WIDTHS = [180, 130, 80]


def _build_format_requests(sheet_ids: dict[str, int]) -> list[dict[str, Any]]:
    """Assemble all formatting requests for the 3 sheets."""
    expenses_id = sheet_ids["Расходы"]
    transfers_id = sheet_ids["Переводы"]
    summary_id = sheet_ids["Сводка"]

    return [
        # Bold headers
        _bold_row_request(expenses_id, row=0, col_count=len(EXPENSES_HEADERS)),
        _bold_row_request(transfers_id, row=0, col_count=len(TRANSFERS_HEADERS)),
        _bold_row_request(summary_id, row=0, col_count=1),  # title
        _bold_row_request(summary_id, row=8, col_count=3),  # category headers (row 9)
        # Date format on column A
        _date_column_request(expenses_id),
        _date_column_request(transfers_id),
        # Freeze header row
        _freeze_row_request(expenses_id),
        _freeze_row_request(transfers_id),
        # Column widths
        *_column_widths_request(expenses_id, _EXPENSES_COL_WIDTHS),
        *_column_widths_request(transfers_id, _TRANSFERS_COL_WIDTHS),
        *_column_widths_request(summary_id, _SUMMARY_COL_WIDTHS),
    ]


async def create_project_spreadsheet(client: SheetsClient, title: str) -> SpreadsheetInfo:
    """Create a fully configured project spreadsheet with 3 sheets.

    Returns identifiers needed to store in the database.
    """
    # 1. Create spreadsheet with named sheets
    result = await client.create_spreadsheet(title, sheet_titles=SHEET_NAMES)
    spreadsheet_id: str = result["spreadsheetId"]
    spreadsheet_url: str = result["spreadsheetUrl"]

    # Extract sheet IDs for formatting requests
    sheet_ids = {
        sheet["properties"]["title"]: sheet["properties"]["sheetId"] for sheet in result["sheets"]
    }

    # 2. Write headers and formulas
    await client.update_values(spreadsheet_id, "Расходы!A1:G1", [EXPENSES_HEADERS])
    await client.update_values(spreadsheet_id, "Переводы!A1:F1", [TRANSFERS_HEADERS])
    await client.update_values(spreadsheet_id, "Сводка!A1:C13", _build_summary_data())

    # 3. Apply formatting
    await client.batch_update(spreadsheet_id, _build_format_requests(sheet_ids))

    return SpreadsheetInfo(spreadsheet_id=spreadsheet_id, spreadsheet_url=spreadsheet_url)
