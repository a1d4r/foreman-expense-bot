"""Shared infrastructure for Google API clients (Sheets, Drive, etc.)."""

from typing import Any, NoReturn

import stamina

from aiogoogle.client import Aiogoogle
from aiogoogle.excs import HTTPError
from aiogoogle.resource import GoogleAPI
from aiohttp import ClientConnectionError
from loguru import logger

from foreman_expense_bot.services.google_errors import GoogleAPIError

_discovery_cache: dict[str, GoogleAPI] = {}


def is_retryable(exc: Exception) -> bool:
    """Return True for transient errors that warrant a retry."""
    return isinstance(exc, ClientConnectionError) or (
        isinstance(exc, HTTPError)
        and getattr(exc.res, "status_code", 0) in {429, 500, 502, 503, 504}
    )


async def discover_cached(aiogoogle: Aiogoogle, api_name: str, api_version: str) -> GoogleAPI:
    """Discover a Google API, caching the result for the process lifetime.

    ``GoogleAPI`` objects are stateless schemas built from the discovery
    document — safe to reuse across requests and ``Aiogoogle`` instances.
    """
    key = f"{api_name}:{api_version}"
    if key not in _discovery_cache:
        _discovery_cache[key] = await aiogoogle.discover(api_name, api_version)
    return _discovery_cache[key]


class BaseGoogleClient:
    """Base for thin async wrappers around Google APIs via aiogoogle."""

    def __init__(self, aiogoogle: Aiogoogle, api: GoogleAPI) -> None:
        self._aiogoogle = aiogoogle
        self._api = api

    @staticmethod
    def _wrap_google_error(
        exc: HTTPError | ClientConnectionError, label: str = "Google API"
    ) -> NoReturn:
        """Wrap a raw Google/aiohttp exception in ``GoogleAPIError``."""
        if isinstance(exc, HTTPError):
            status = getattr(exc.res, "status_code", None)
            logger.error(
                "{label} HTTP error: status_code={status_code}", label=label, status_code=status
            )
            raise GoogleAPIError(
                f"{label} error (HTTP {status}): {exc}", status_code=status
            ) from exc
        # ClientConnectionError
        logger.error("{label} connection error: {error}", label=label, error=str(exc))
        raise GoogleAPIError(f"{label} connection error: {exc}") from exc

    async def _execute(self, request: Any) -> Any:
        """Execute a Google API request with retry and error wrapping.

        Retryable errors (429, 5xx, connection errors) are retried via stamina.
        After retries are exhausted, or for non-retryable HTTP errors,
        the exception is wrapped in ``GoogleAPIError``.
        """
        try:
            return await self._execute_with_retry(request)
        except (HTTPError, ClientConnectionError) as exc:
            self._wrap_google_error(exc)

    @stamina.retry(on=is_retryable, attempts=4, wait_initial=1.0, wait_max=30.0)
    async def _execute_with_retry(self, request: Any) -> Any:
        return await self._aiogoogle.as_user(request)  # type: ignore[no-untyped-call]
