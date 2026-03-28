"""Tests for loguru logging setup."""

from typing import TYPE_CHECKING

import logging
import sys

import pytest

from loguru import logger

from foreman_expense_bot.logging import setup_logging

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


@pytest.fixture(autouse=True)
def _clean_logger():
    """Reset loguru and stdlib logging to a known state after each test."""
    # Save stdlib root logger state.
    original_handlers = logging.root.handlers[:]
    original_level = logging.root.level

    yield

    # Restore loguru.
    logger.remove()
    logger.add(sys.stderr, level="DEBUG")

    # Restore stdlib root logger.
    logging.root.handlers = original_handlers
    logging.root.level = original_level


@pytest.fixture
def settings_text(settings: Settings) -> Settings:
    return settings.model_copy(update={"log_level": "DEBUG", "log_format": "text"})


@pytest.fixture
def settings_json(settings: Settings) -> Settings:
    return settings.model_copy(update={"log_level": "INFO", "log_format": "json"})


class TestSetupLogging:
    def test_text_format_output(
        self, settings_text: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        setup_logging(settings_text)
        logger.info("hello text")
        captured = capsys.readouterr()
        assert "hello text" in captured.err

    def test_json_format_output(
        self, settings_json: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        setup_logging(settings_json)
        logger.info("hello json")
        captured = capsys.readouterr()
        # serialize=True outputs JSON with "text" key.
        assert '"text"' in captured.err
        assert "hello json" in captured.err

    def test_log_level_filters_messages(
        self, settings: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        warn_settings = settings.model_copy(update={"log_level": "WARNING", "log_format": "text"})
        setup_logging(warn_settings)
        logger.debug("debug msg")
        logger.info("info msg")
        logger.warning("warn msg")
        captured = capsys.readouterr()
        assert "debug msg" not in captured.err
        assert "info msg" not in captured.err
        assert "warn msg" in captured.err

    def test_bind_extra_visible_in_text_format(
        self, settings_text: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        setup_logging(settings_text)
        logger.bind(user_id=12345).info("action")
        captured = capsys.readouterr()
        assert "user_id=12345" in captured.err
        assert "action" in captured.err


class TestInterceptHandler:
    def test_stdlib_logging_routed_to_loguru(
        self, settings_text: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        setup_logging(settings_text)
        stdlib_logger = logging.getLogger("test.intercept")
        stdlib_logger.warning("stdlib warning")
        captured = capsys.readouterr()
        assert "stdlib warning" in captured.err

    def test_stdlib_debug_filtered_by_loguru_level(
        self, settings: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        info_settings = settings.model_copy(update={"log_level": "INFO", "log_format": "text"})
        setup_logging(info_settings)
        stdlib_logger = logging.getLogger("test.filter")
        stdlib_logger.debug("should not appear")
        captured = capsys.readouterr()
        assert "should not appear" not in captured.err

    def test_stdlib_exception_includes_traceback(
        self, settings_text: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        setup_logging(settings_text)
        stdlib_logger = logging.getLogger("test.exception")
        try:
            msg = "test error"
            raise ValueError(msg)  # noqa: TRY301
        except ValueError:
            stdlib_logger.exception("caught error")
        captured = capsys.readouterr()
        assert "caught error" in captured.err
        assert "ValueError" in captured.err
