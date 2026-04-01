"""Pydantic Logfire observability: configuration and auto-instrumentation."""

from typing import TYPE_CHECKING

import logging

import logfire

from loguru import logger

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


def setup_observability(settings: Settings) -> None:
    """Configure Logfire and instrument libraries.

    Must be called **after** :func:`setup_logging` and **before**
    creating the bot / dispatcher / DI container so that every library
    client created later is automatically traced.

    When ``LOGFIRE_TOKEN`` is not set, spans are still collected locally
    (useful for dev) but nothing is sent to the Logfire backend.
    """
    logfire.configure(
        token=settings.logfire_token,
        service_name=settings.logfire_service_name,
        environment=settings.logfire_environment,
        send_to_logfire="if-token-present",
        console=False,  # loguru already handles console output
    )

    # Auto-instrument libraries.
    logfire.instrument_pydantic_ai()
    logfire.instrument_sqlalchemy()
    logfire.instrument_asyncpg()
    logfire.instrument_redis()
    logfire.instrument_aiohttp_client()
    logfire.instrument_httpx()

    # Suppress noisy urllib3 logs from logfire's own HTTP transport.
    # logfire.configure() adds handlers that bypass our loguru InterceptHandler,
    # causing raw "POST /v1/traces HTTP/1.1" lines in stderr.
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    # Forward loguru logs → Logfire so existing log calls appear as spans.
    # logfire.loguru_handler() returns a dict compatible with logger.configure(),
    # so we extract "sink" and pass the rest as kwargs to logger.add().
    handler = logfire.loguru_handler()
    logger.add(handler.pop("sink"), **handler)
