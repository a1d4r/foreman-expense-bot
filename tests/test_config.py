import pytest

from pydantic import ValidationError

from foreman_expense_bot.config import Settings


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "test-token-123")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://bot:pw@localhost:5432/foreman_bot")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "my-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "my-client-secret")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "my-refresh-token")
    monkeypatch.setenv("LLM_VISION_MODEL", "google:gemini-3-flash")
    monkeypatch.setenv("LLM_TEXT_MODEL", "google:gemini-3-flash")
    monkeypatch.setenv("FOREMAN_TELEGRAM_IDS", "[111111111, 222222222]")

    settings = Settings(_env_file=None)

    assert settings.bot_token.get_secret_value() == "test-token-123"
    assert settings.database_url == "postgresql+asyncpg://bot:pw@localhost:5432/foreman_bot"
    assert settings.redis_url == "redis://localhost:6379/0"
    assert settings.google_client_id == "my-client-id.apps.googleusercontent.com"
    assert settings.google_client_secret.get_secret_value() == "my-client-secret"
    assert settings.google_refresh_token.get_secret_value() == "my-refresh-token"
    assert settings.llm_vision_model == "google:gemini-3-flash"
    assert settings.llm_text_model == "google:gemini-3-flash"
    assert settings.foreman_telegram_ids == [111111111, 222222222]


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "tok")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "token")
    monkeypatch.setenv("FOREMAN_TELEGRAM_IDS", "[123]")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("LLM_VISION_MODEL", raising=False)
    monkeypatch.delenv("LLM_TEXT_MODEL", raising=False)

    settings = Settings(_env_file=None)

    assert settings.redis_url == "redis://localhost:6379/0"
    assert settings.llm_vision_model == "google:gemini-3-flash"
    assert settings.llm_text_model == "google:gemini-3-flash"


def test_foreman_telegram_ids_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "tok")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "token")
    monkeypatch.delenv("FOREMAN_TELEGRAM_IDS", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
