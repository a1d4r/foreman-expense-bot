from typing import Literal

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from foreman_expense_bot.types import TelegramId


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    google_client_id: str
    google_client_secret: str
    google_refresh_token: str
    llm_vision_model: str = "anthropic:claude-sonnet-4-20250514"
    llm_text_model: str = "google:gemini-2.0-flash"
    google_drive_root_folder_id: str
    foreman_telegram_ids: list[TelegramId]
    log_level: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = (
        "INFO"
    )
    log_format: Literal["text", "json"] = "text"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
