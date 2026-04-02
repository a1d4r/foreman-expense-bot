"""Tests for shared Google API infrastructure: is_retryable, BaseGoogleClient, discover_cached."""

from typing import Any

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
import stamina

from aiogoogle.excs import HTTPError
from aiohttp import ClientConnectionError, ServerTimeoutError

from foreman_expense_bot.services.google_base import (
    BaseGoogleClient,
    _discovery_cache,
    discover_cached,
    is_retryable,
)
from foreman_expense_bot.services.google_errors import GoogleAPIError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_http_error(status_code: int) -> HTTPError:
    res = MagicMock()
    res.status_code = status_code
    return HTTPError(f"HTTP {status_code}", res=res)


# ---------------------------------------------------------------------------
# is_retryable predicate
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
def test_is_retryable_true(status_code: int) -> None:
    assert is_retryable(make_http_error(status_code)) is True


@pytest.mark.parametrize("status_code", [400, 401, 403, 404, 409, 422])
def test_is_retryable_false(status_code: int) -> None:
    assert is_retryable(make_http_error(status_code)) is False


def test_is_retryable_no_response() -> None:
    """HTTPError without response object should not be retried."""
    exc = HTTPError("Connection lost", res=None)
    assert is_retryable(exc) is False


def test_is_retryable_connection_error() -> None:
    assert is_retryable(ClientConnectionError("Connection refused")) is True


def test_is_retryable_timeout() -> None:
    assert is_retryable(ServerTimeoutError("read timeout")) is True


def test_is_retryable_non_http_error() -> None:
    assert is_retryable(ValueError("not an HTTP error")) is False


# ---------------------------------------------------------------------------
# BaseGoogleClient._execute retry behaviour
# ---------------------------------------------------------------------------


class _StubClient(BaseGoogleClient):
    """Minimal concrete subclass for testing the base class."""

    async def do(self, request: Any) -> Any:
        return await self._execute(request)


@pytest.fixture(autouse=True)
def _disable_retries() -> Iterator[None]:
    """Single attempt, no backoff delays — fail fast in tests."""
    with stamina.set_testing(True, attempts=1):
        yield


@pytest.fixture
def aiogoogle() -> AsyncMock:
    ag = AsyncMock()
    ag.as_user = AsyncMock(return_value={})
    return ag


async def test_retry_succeeds_after_transient_error(aiogoogle: AsyncMock) -> None:
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=[make_http_error(429), {"ok": True}])
        client = _StubClient(aiogoogle, MagicMock())

        result = await client.do("req")

    assert result == {"ok": True}
    assert aiogoogle.as_user.call_count == 2


async def test_no_retry_on_client_error(aiogoogle: AsyncMock) -> None:
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=make_http_error(400))
        client = _StubClient(aiogoogle, MagicMock())

        with pytest.raises(GoogleAPIError) as exc_info:
            await client.do("req")

    assert exc_info.value.status_code == 400
    assert aiogoogle.as_user.call_count == 1


async def test_retry_exhausted(aiogoogle: AsyncMock) -> None:
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=make_http_error(500))
        client = _StubClient(aiogoogle, MagicMock())

        with pytest.raises(GoogleAPIError) as exc_info:
            await client.do("req")

    assert exc_info.value.status_code == 500
    assert aiogoogle.as_user.call_count == 4


async def test_connection_error_wrapped(aiogoogle: AsyncMock) -> None:
    """ClientConnectionError is wrapped in GoogleAPIError after retry exhaustion."""
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(side_effect=ClientConnectionError("Connection refused"))
        client = _StubClient(aiogoogle, MagicMock())

        with pytest.raises(GoogleAPIError) as exc_info:
            await client.do("req")

    assert exc_info.value.status_code is None
    assert "connection error" in str(exc_info.value).lower()
    assert aiogoogle.as_user.call_count == 4


async def test_google_api_error_preserves_cause(aiogoogle: AsyncMock) -> None:
    """GoogleAPIError.__cause__ is the original HTTPError."""
    aiogoogle.as_user = AsyncMock(side_effect=make_http_error(403))
    client = _StubClient(aiogoogle, MagicMock())

    with pytest.raises(GoogleAPIError) as exc_info:
        await client.do("req")

    assert isinstance(exc_info.value.__cause__, HTTPError)


# ---------------------------------------------------------------------------
# discover_cached
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_discovery_cache() -> Iterator[None]:
    """Ensure each test starts with an empty cache."""
    _discovery_cache.clear()
    yield
    _discovery_cache.clear()


async def test_discover_cached_calls_discover_once(aiogoogle: AsyncMock) -> None:
    fake_api = MagicMock()
    aiogoogle.discover = AsyncMock(return_value=fake_api)

    result1 = await discover_cached(aiogoogle, "drive", "v3")
    result2 = await discover_cached(aiogoogle, "drive", "v3")

    assert result1 is fake_api
    assert result2 is fake_api
    aiogoogle.discover.assert_called_once_with("drive", "v3")


async def test_discover_cached_separate_apis(aiogoogle: AsyncMock) -> None:
    drive_api = MagicMock(name="drive")
    sheets_api = MagicMock(name="sheets")
    aiogoogle.discover = AsyncMock(side_effect=[drive_api, sheets_api])

    result_drive = await discover_cached(aiogoogle, "drive", "v3")
    result_sheets = await discover_cached(aiogoogle, "sheets", "v4")

    assert result_drive is drive_api
    assert result_sheets is sheets_api
    assert aiogoogle.discover.call_count == 2
