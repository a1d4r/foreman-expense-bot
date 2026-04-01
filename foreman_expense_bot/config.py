from typing import Literal

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from foreman_expense_bot.types import TelegramId


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: SecretStr
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    google_client_id: str
    google_client_secret: SecretStr
    google_refresh_token: SecretStr
    llm_vision_model: str = "openai/gpt-4.1-mini"
    llm_vision_base_url: str | None = None
    llm_vision_api_key: SecretStr | None = None
    llm_text_model: str = "openai/gpt-4.1-nano"
    llm_text_base_url: str | None = None
    llm_text_api_key: SecretStr | None = None
    google_drive_root_folder_id: str
    foreman_telegram_ids: list[TelegramId]
    timezone: ZoneInfo = ZoneInfo("Europe/Moscow")
    log_level: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = (
        "INFO"
    )
    log_format: Literal["text", "json"] = "text"
    logfire_token: str | None = None
    logfire_service_name: str = "foreman-expense-bot"
    logfire_environment: str = "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
