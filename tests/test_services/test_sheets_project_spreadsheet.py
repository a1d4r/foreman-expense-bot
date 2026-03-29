"""Tests for project spreadsheet creation."""

from typing import Any

from unittest.mock import AsyncMock, call

import pytest

from foreman_expense_bot.services.sheets.project_spreadsheet import (
    EXPENSES_HEADERS,
    SHEET_NAMES,
    TRANSFERS_HEADERS,
    SpreadsheetInfo,
    _build_format_requests,
    _build_summary_data,
    create_project_spreadsheet,
)

SPREADSHEET_ID = "spreadsheet-123"
SPREADSHEET_URL = "https://docs.google.com/spreadsheets/d/spreadsheet-123"


def _fake_create_response() -> dict[str, Any]:
    """Fake response from SheetsClient.create_spreadsheet."""
    return {
        "spreadsheetId": SPREADSHEET_ID,
        "spreadsheetUrl": SPREADSHEET_URL,
        "sheets": [
            {"properties": {"title": "Расходы", "sheetId": 0}},
            {"properties": {"title": "Переводы", "sheetId": 1}},
            {"properties": {"title": "Сводка", "sheetId": 2}},
        ],
    }


@pytest.fixture
def mock_client() -> AsyncMock:
    client = AsyncMock()
    client.create_spreadsheet.return_value = _fake_create_response()
    client.update_values.return_value = {}
    client.batch_update.return_value = {}
    return client


# --- create_project_spreadsheet ---


async def test_creates_spreadsheet_with_correct_sheets(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Тестовый объект")

    mock_client.create_spreadsheet.assert_called_once_with(
        "Тестовый объект", sheet_titles=SHEET_NAMES
    )


async def test_returns_spreadsheet_info(mock_client: AsyncMock) -> None:
    result = await create_project_spreadsheet(mock_client, "Объект")

    assert isinstance(result, SpreadsheetInfo)
    assert result.spreadsheet_id == SPREADSHEET_ID
    assert result.spreadsheet_url == SPREADSHEET_URL


async def test_writes_expenses_headers(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Объект")

    mock_client.update_values.assert_any_call(SPREADSHEET_ID, "Расходы!A1:G1", [EXPENSES_HEADERS])


async def test_writes_transfers_headers(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Объект")

    mock_client.update_values.assert_any_call(
        SPREADSHEET_ID, "Переводы!A1:F1", [TRANSFERS_HEADERS]
    )


async def test_writes_summary_content(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Объект")

    summary_call = mock_client.update_values.call_args_list[2]
    assert summary_call == call(SPREADSHEET_ID, "Сводка!A1:C13", _build_summary_data())


async def test_calls_batch_update_for_formatting(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Объект")

    mock_client.batch_update.assert_called_once()
    args = mock_client.batch_update.call_args
    assert args[0][0] == SPREADSHEET_ID
    # 4 bold + 2 date + 2 freeze + 7+6+3 column widths = 24
    assert len(args[0][1]) == 24


async def test_update_values_called_three_times(mock_client: AsyncMock) -> None:
    await create_project_spreadsheet(mock_client, "Объект")

    assert mock_client.update_values.call_count == 3


async def test_create_error_skips_remaining_steps(mock_client: AsyncMock) -> None:
    mock_client.create_spreadsheet.side_effect = Exception("API error")

    with pytest.raises(Exception, match="API error"):
        await create_project_spreadsheet(mock_client, "Fail")

    mock_client.update_values.assert_not_called()
    mock_client.batch_update.assert_not_called()


# --- _build_summary_data ---


def test_summary_data_has_13_rows() -> None:
    data = _build_summary_data()
    assert len(data) == 13


def test_summary_title() -> None:
    data = _build_summary_data()
    assert data[0] == ["Финансовая сводка"]


def test_summary_totals_formulas() -> None:
    data = _build_summary_data()
    assert data[2][0] == "Всего переведено"
    assert data[2][1] == "=SUM('Переводы'!B:B)"
    assert data[3][0] == "Всего потрачено"
    assert data[3][1] == "=SUM('Расходы'!D:D)"
    assert data[4][0] == "Остаток"
    assert data[4][1] == "=B3-B4"


def test_summary_category_headers() -> None:
    data = _build_summary_data()
    assert data[8] == ["Категория", "Сумма", "%"]


@pytest.mark.parametrize(
    ("row_idx", "category"), [(9, "Материалы"), (10, "Работа"), (11, "Доставка"), (12, "Прочее")]
)
def test_summary_category_rows(row_idx: int, category: str) -> None:
    data = _build_summary_data()
    row = data[row_idx]
    assert row[0] == category
    assert f'"{category}"' in row[1]  # SUMIF formula references category name
    assert row[2].startswith("=IF(B4=0,0,")


def test_summary_empty_rows() -> None:
    data = _build_summary_data()
    for idx in (1, 5, 6, 7):
        assert data[idx] == [], f"Row {idx + 1} should be empty"


# --- _build_format_requests ---


def test_format_requests_count() -> None:
    sheet_ids = {"Расходы": 0, "Переводы": 1, "Сводка": 2}
    requests = _build_format_requests(sheet_ids)
    # 4 bold + 2 date + 2 freeze + 7+6+3 column widths = 24
    assert len(requests) == 24


def test_format_requests_contain_bold_headers() -> None:
    sheet_ids = {"Расходы": 0, "Переводы": 1, "Сводка": 2}
    requests = _build_format_requests(sheet_ids)

    bold_requests = [r for r in requests if "repeatCell" in r and _is_bold(r)]
    assert len(bold_requests) == 4  # expenses, transfers, summary title, summary categories


def test_format_requests_contain_date_format() -> None:
    sheet_ids = {"Расходы": 10, "Переводы": 20, "Сводка": 30}
    requests = _build_format_requests(sheet_ids)

    date_requests = [r for r in requests if "repeatCell" in r and _is_date_format(r)]
    assert len(date_requests) == 2

    date_sheet_ids = {r["repeatCell"]["range"]["sheetId"] for r in date_requests}
    assert date_sheet_ids == {10, 20}


def test_format_requests_contain_frozen_rows() -> None:
    sheet_ids = {"Расходы": 10, "Переводы": 20, "Сводка": 30}
    requests = _build_format_requests(sheet_ids)

    freeze_requests = [r for r in requests if "updateSheetProperties" in r]
    assert len(freeze_requests) == 2

    frozen_sheet_ids = {
        r["updateSheetProperties"]["properties"]["sheetId"] for r in freeze_requests
    }
    assert frozen_sheet_ids == {10, 20}


def test_date_format_starts_from_row_1() -> None:
    """Date format should not apply to header row (row 0)."""
    sheet_ids = {"Расходы": 0, "Переводы": 1, "Сводка": 2}
    requests = _build_format_requests(sheet_ids)

    date_requests = [r for r in requests if "repeatCell" in r and _is_date_format(r)]
    for req in date_requests:
        assert req["repeatCell"]["range"]["startRowIndex"] == 1


def test_format_requests_contain_column_widths() -> None:
    sheet_ids = {"Расходы": 10, "Переводы": 20, "Сводка": 30}
    requests = _build_format_requests(sheet_ids)

    width_requests = [r for r in requests if "updateDimensionProperties" in r]
    assert len(width_requests) == 7 + 6 + 3  # expenses + transfers + summary

    by_sheet = dict.fromkeys((10, 20, 30), 0)
    for r in width_requests:
        sid = r["updateDimensionProperties"]["range"]["sheetId"]
        by_sheet[sid] += 1
    assert by_sheet == {10: 7, 20: 6, 30: 3}


# --- helpers ---


def _is_bold(req: dict[str, Any]) -> bool:
    cell = req.get("repeatCell", {}).get("cell", {})
    return cell.get("userEnteredFormat", {}).get("textFormat", {}).get("bold") is True


def _is_date_format(req: dict[str, Any]) -> bool:
    cell = req.get("repeatCell", {}).get("cell", {})
    fmt = cell.get("userEnteredFormat", {}).get("numberFormat", {})
    return bool(fmt.get("type") == "DATE")
