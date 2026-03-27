from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    google_service_account_json: str
    llm_vision_model: str = "anthropic:claude-sonnet-4-20250514"
    llm_text_model: str = "google:gemini-2.0-flash"
    foreman_telegram_ids: list[int]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
