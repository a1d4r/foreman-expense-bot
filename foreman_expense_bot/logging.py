"""Loguru-based logging setup with stdlib logging interception."""

from typing import TYPE_CHECKING, Any

import logging
import sys

from loguru import logger

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


class _InterceptHandler(logging.Handler):
    """Route stdlib logging records to loguru.

    This ensures libraries using stdlib logging (aiogram, stamina,
    sqlalchemy, aiogoogle, etc.) emit through loguru.
    """

    def emit(self, record: logging.LogRecord) -> None:  # noqa: PLR6301
        # Map stdlib level to loguru level name.
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find the caller frame so loguru reports the correct source.
        frame = logging.currentframe()
        depth = 0
        while frame and (depth == 0 or frame.f_code.co_filename == logging.__file__):
            frame = frame.f_back  # type: ignore[assignment]
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def _text_format(record: dict[str, Any]) -> str:
    """Build loguru format string, appending ``extra`` bind-variables when present."""
    extra: dict[str, Any] = record["extra"]
    if extra:
        pairs = " ".join(f"{k}={v}" for k, v in extra.items())
        extra_part = " | " + pairs.replace("{", "{{").replace("}", "}}")
    else:
        extra_part = ""
    return (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>" + extra_part + "\n{exception}"
    )


def setup_logging(settings: Settings) -> None:
    """Configure loguru as the single logging sink.

    Must be called **before** initializing aiogram / dishka / etc.
    so the :class:`_InterceptHandler` captures all library loggers.
    """
    is_json = settings.log_format == "json"

    # Remove default loguru handler.
    logger.remove()

    # Add stderr sink with settings from config.
    kwargs: dict[str, Any] = {
        "level": settings.log_level,
        "serialize": is_json,
        "diagnose": not is_json,
        "backtrace": not is_json,
        "colorize": not is_json,
    }
    if not is_json:
        kwargs["format"] = _text_format
    logger.add(sys.stderr, **kwargs)

    # Intercept all stdlib logging → loguru.
    logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
