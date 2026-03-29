"""Tests for SheetsClient — CRUD wrapper over aiogoogle Sheets API v4."""

from typing import Any

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
import stamina

from aiogoogle.excs import HTTPError
from aiohttp import ClientConnectionError, ServerTimeoutError

from foreman_expense_bot.services.sheets.client import SheetsClient, _is_retryable


@pytest.fixture(autouse=True)
def _disable_retries() -> Iterator[None]:
    """Single attempt, no backoff delays — fail fast in tests."""
    with stamina.set_testing(True, attempts=1):
        yield


@pytest.fixture
def mock_api() -> MagicMock:
    """Fake GoogleAPI object (normally returned by discover())."""
    api = MagicMock()
    api.spreadsheets.create = MagicMock(return_value="create_req")
    api.spreadsheets.values.append = MagicMock(return_value="append_req")
    api.spreadsheets.values.update = MagicMock(return_value="update_req")
    api.spreadsheets.values.get = MagicMock(return_value="get_req")
    api.spreadsheets.batchUpdate = MagicMock(return_value="batch_req")
    return api


@pytest.fixture
def aiogoogle() -> AsyncMock:
    """Mocked Aiogoogle instance."""
    ag = AsyncMock()
    ag.as_user = AsyncMock(return_value={})
    return ag


@pytest.fixture
def client(aiogoogle: AsyncMock, mock_api: MagicMock) -> SheetsClient:
    return SheetsClient(aiogoogle, mock_api)


# --- create_spreadsheet ---


async def test_create_spreadsheet(
    client: SheetsClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    aiogoogle.as_user.return_value = {
        "spreadsheetId": "abc123",
        "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/abc123",
    }

    result = await client.create_spreadsheet("Test", sheet_titles=["Sheet1", "Sheet2"])

    assert result["spreadsheetId"] == "abc123"
    mock_api.spreadsheets.create.assert_called_once()
    call_kwargs = mock_api.spreadsheets.create.call_args.kwargs
    body: dict[str, Any] = call_kwargs["json"]
    assert body["properties"]["title"] == "Test"
    assert len(body["sheets"]) == 2
    assert body["sheets"][0]["properties"]["title"] == "Sheet1"


async def test_create_spreadsheet_no_sheets(client: SheetsClient, mock_api: MagicMock) -> None:
    await client.create_spreadsheet("Test")

    call_kwargs = mock_api.spreadsheets.create.call_args.kwargs
    body: dict[str, Any] = call_kwargs["json"]
    assert "sheets" not in body


# --- append_row ---


async def test_append_row(client: SheetsClient, aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    aiogoogle.as_user.return_value = {"updates": {"updatedRows": 1}}

    result = await client.append_row("sid", "Расходы", ["01.01.2026", "Материалы", 5000])

    assert result["updates"]["updatedRows"] == 1
    call_kwargs = mock_api.spreadsheets.values.append.call_args.kwargs
    assert call_kwargs["spreadsheetId"] == "sid"
    assert call_kwargs["range"] == "Расходы!A1"
    assert call_kwargs["valueInputOption"] == "USER_ENTERED"
    assert call_kwargs["json"]["values"] == [["01.01.2026", "Материалы", 5000]]


# --- update_values ---


async def test_update_values(
    client: SheetsClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    aiogoogle.as_user.return_value = {"updatedCells": 3}

    result = await client.update_values("sid", "Sheet1!A1:C1", [["a", "b", "c"]])

    assert result["updatedCells"] == 3
    call_kwargs = mock_api.spreadsheets.values.update.call_args.kwargs
    assert call_kwargs["spreadsheetId"] == "sid"
    assert call_kwargs["range"] == "Sheet1!A1:C1"
    assert call_kwargs["valueInputOption"] == "USER_ENTERED"
    assert call_kwargs["json"]["values"] == [["a", "b", "c"]]


# --- get_values ---


async def test_get_values(client: SheetsClient, aiogoogle: AsyncMock) -> None:
    aiogoogle.as_user.return_value = {"values": [["A", "B"], ["1", "2"]]}

    result = await client.get_values("sid", "Sheet1!A1:B2")

    assert result == [["A", "B"], ["1", "2"]]


async def test_get_values_empty(client: SheetsClient, aiogoogle: AsyncMock) -> None:
    aiogoogle.as_user.return_value = {}

    result = await client.get_values("sid", "Sheet1!A1:Z100")

    assert result == []


# --- batch_update ---


async def test_batch_update(
    client: SheetsClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    requests = [{"updateSheetProperties": {"properties": {"title": "New"}, "fields": "title"}}]
    aiogoogle.as_user.return_value = {"replies": [{}]}

    result = await client.batch_update("sid", requests)

    assert result["replies"] == [{}]
    call_kwargs = mock_api.spreadsheets.batchUpdate.call_args.kwargs
    assert call_kwargs["spreadsheetId"] == "sid"
    assert call_kwargs["json"]["requests"] == requests


# --- _is_retryable predicate ---


def _make_http_error(status_code: int) -> HTTPError:
    res = MagicMock()
    res.status_code = status_code
    return HTTPError(f"HTTP {status_code}", res=res)


@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
def test_is_retryable_true(status_code: int) -> None:
    assert _is_retryable(_make_http_error(status_code)) is True


@pytest.mark.parametrize("status_code", [400, 401, 403, 404, 409, 422])
def test_is_retryable_false(status_code: int) -> None:
    assert _is_retryable(_make_http_error(status_code)) is False


def test_is_retryable_no_response() -> None:
    """HTTPError without response object should not be retried."""
    exc = HTTPError("Connection lost", res=None)
    assert _is_retryable(exc) is False


def test_is_retryable_connection_error() -> None:
    """Connection errors should always be retried."""
    assert _is_retryable(ClientConnectionError("Connection refused")) is True


def test_is_retryable_timeout() -> None:
    """Timeouts (subclass of ClientConnectionError) should be retried."""
    assert _is_retryable(ServerTimeoutError("read timeout")) is True


def test_is_retryable_non_http_error() -> None:
    assert _is_retryable(ValueError("not an HTTP error")) is False


# --- retry behaviour ---


async def test_retry_succeeds_after_transient_error(
    aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    """Should retry on retryable status and succeed on next attempt."""
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=[_make_http_error(429), {"spreadsheetId": "ok"}])
        client = SheetsClient(aiogoogle, mock_api)

        result = await client.create_spreadsheet("Retry test")

    assert result["spreadsheetId"] == "ok"
    assert aiogoogle.as_user.call_count == 2


async def test_no_retry_on_client_error(aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    """Should NOT retry on 400 — raise immediately."""
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=_make_http_error(400))
        client = SheetsClient(aiogoogle, mock_api)

        with pytest.raises(HTTPError):
            await client.create_spreadsheet("Bad request")

    assert aiogoogle.as_user.call_count == 1


async def test_retry_exhausted(aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    """Should raise after all retry attempts are exhausted."""
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=_make_http_error(500))
        client = SheetsClient(aiogoogle, mock_api)

        with pytest.raises(HTTPError):
            await client.create_spreadsheet("Server error")

    assert aiogoogle.as_user.call_count == 4  # 1 initial + 3 retries
