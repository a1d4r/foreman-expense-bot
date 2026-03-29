"""Tests for LLM model factory."""

from pydantic import SecretStr
from pydantic_ai.models.openai import OpenAIChatModel

from foreman_expense_bot.config import Settings
from foreman_expense_bot.services.llm.model_factory import (
    LLMModels,
    create_llm_models,
    create_model,
)


class TestCreateModel:
    def test_without_base_url_returns_string(self) -> None:
        result = create_model("google:gemini-3-flash")
        assert result == "google:gemini-3-flash"
        assert isinstance(result, str)

    def test_with_base_url_returns_openai_model(self) -> None:
        result = create_model(
            "gemini-2.0-flash", base_url="https://api.vsellm.ru/v1", api_key="sk-test-key"
        )
        assert isinstance(result, OpenAIChatModel)
        assert result.model_name == "gemini-2.0-flash"

    def test_with_base_url_without_api_key(self) -> None:
        result = create_model("gpt-4o", base_url="https://custom-proxy.example.com/v1")
        assert isinstance(result, OpenAIChatModel)
        assert result.model_name == "gpt-4o"


class TestCreateLLMModels:
    def test_both_models_as_strings(self) -> None:
        """Default settings — no base_url, both models are strings."""
        settings = Settings(_env_file=".env.test")
        models = create_llm_models(settings)
        assert isinstance(models, LLMModels)
        assert isinstance(models.text, str)
        assert isinstance(models.vision, str)

    def test_text_with_base_url(self) -> None:
        settings = Settings(
            _env_file=".env.test",
            llm_text_base_url="https://api.vsellm.ru/v1",
            llm_text_api_key=SecretStr("sk-text-key"),
            llm_text_model="gemini-2.0-flash",
        )

        models = create_llm_models(settings)

        assert isinstance(models.text, OpenAIChatModel)
        assert models.text.model_name == "gemini-2.0-flash"
        assert isinstance(models.vision, str)

    def test_vision_with_base_url(self) -> None:
        settings = Settings(
            _env_file=".env.test",
            llm_vision_base_url="https://api.vsellm.ru/v1",
            llm_vision_api_key=SecretStr("sk-vision-key"),
            llm_vision_model="gemini-2.0-flash",
        )

        models = create_llm_models(settings)

        assert isinstance(models.vision, OpenAIChatModel)
        assert models.vision.model_name == "gemini-2.0-flash"
        assert isinstance(models.text, str)

    def test_both_with_base_url(self) -> None:
        settings = Settings(
            _env_file=".env.test",
            llm_text_base_url="https://proxy.example.com/v1",
            llm_text_api_key=SecretStr("sk-text"),
            llm_text_model="model-a",
            llm_vision_base_url="https://proxy.example.com/v1",
            llm_vision_api_key=SecretStr("sk-vision"),
            llm_vision_model="model-b",
        )

        models = create_llm_models(settings)

        assert isinstance(models.text, OpenAIChatModel)
        assert isinstance(models.vision, OpenAIChatModel)
        assert models.text.model_name == "model-a"
        assert models.vision.model_name == "model-b"


class TestSettingsLLMFields:
    def test_default_base_url_is_none(self) -> None:
        settings = Settings(_env_file=".env.test")
        assert settings.llm_text_base_url is None
        assert settings.llm_text_api_key is None
        assert settings.llm_vision_base_url is None
        assert settings.llm_vision_api_key is None
