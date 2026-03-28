from pathlib import Path

import pytest

from pydantic import ValidationError

from foreman_expense_bot.config import Settings


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "test-token-123")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://bot:pw@localhost:5432/foreman_bot")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", "/path/to/sa.json")
    monkeypatch.setenv("LLM_VISION_MODEL", "anthropic:claude-sonnet-4-20250514")
    monkeypatch.setenv("LLM_TEXT_MODEL", "google:gemini-2.0-flash")
    monkeypatch.setenv("FOREMAN_TELEGRAM_IDS", "[111111111, 222222222]")

    settings = Settings()

    assert settings.bot_token == "test-token-123"  # noqa: S105
    assert settings.database_url == "postgresql+asyncpg://bot:pw@localhost:5432/foreman_bot"
    assert settings.redis_url == "redis://localhost:6379/0"
    assert settings.google_service_account_file == Path("/path/to/sa.json")
    assert settings.llm_vision_model == "anthropic:claude-sonnet-4-20250514"
    assert settings.llm_text_model == "google:gemini-2.0-flash"
    assert settings.foreman_telegram_ids == [111111111, 222222222]


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "tok")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", "/tmp/sa.json")
    monkeypatch.setenv("FOREMAN_TELEGRAM_IDS", "[123]")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("LLM_VISION_MODEL", raising=False)
    monkeypatch.delenv("LLM_TEXT_MODEL", raising=False)

    settings = Settings(_env_file=None)

    assert settings.redis_url == "redis://localhost:6379/0"
    assert settings.llm_vision_model == "anthropic:claude-sonnet-4-20250514"
    assert settings.llm_text_model == "google:gemini-2.0-flash"


def test_foreman_telegram_ids_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "tok")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", "/tmp/sa.json")
    monkeypatch.delenv("FOREMAN_TELEGRAM_IDS", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
