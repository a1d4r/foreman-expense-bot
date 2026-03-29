"""Factory for creating LLM model instances based on configuration."""

from typing import TYPE_CHECKING

from dataclasses import dataclass

from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

if TYPE_CHECKING:
    from pydantic import SecretStr

    from foreman_expense_bot.config import Settings

type LLMModel = str | Model


def create_model(
    model_name: str, base_url: str | None = None, api_key: str | None = None
) -> LLMModel:
    """Create an LLM model instance.

    If base_url is provided, creates an OpenAIChatModel with OpenAIProvider
    for OpenAI-compatible APIs. Otherwise, returns the model name string
    for pydantic-ai to resolve by prefix.
    """
    if base_url is not None:
        provider = OpenAIProvider(base_url=base_url, api_key=api_key)
        return OpenAIChatModel(model_name, provider=provider)
    return model_name


@dataclass(frozen=True, slots=True)
class LLMModels:
    """Container for text and vision LLM models, provided through DI."""

    text: LLMModel
    vision: LLMModel


def _get_secret(value: SecretStr | None) -> str | None:
    return value.get_secret_value() if value is not None else None


def create_llm_models(settings: Settings) -> LLMModels:
    """Create both LLM models from application settings."""
    return LLMModels(
        text=create_model(
            settings.llm_text_model,
            settings.llm_text_base_url,
            _get_secret(settings.llm_text_api_key),
        ),
        vision=create_model(
            settings.llm_vision_model,
            settings.llm_vision_base_url,
            _get_secret(settings.llm_vision_api_key),
        ),
    )
