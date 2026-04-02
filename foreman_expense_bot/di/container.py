from dishka import AsyncContainer, ValidationSettings, make_async_container
from dishka.integrations.aiogram import AiogramProvider

from foreman_expense_bot.config import Settings
from foreman_expense_bot.di.providers import (
    ConfigProvider,
    DatabaseProvider,
    GoogleProvider,
    LLMProvider,
    LockProvider,
    RepositoryProvider,
    ServiceProvider,
)


def create_container(settings: Settings) -> AsyncContainer:
    return make_async_container(
        ConfigProvider(),
        DatabaseProvider(),
        GoogleProvider(),
        LLMProvider(),
        LockProvider(),
        RepositoryProvider(),
        ServiceProvider(),
        AiogramProvider(),
        context={Settings: settings},
        validation_settings=ValidationSettings(nothing_overridden=True, implicit_override=True),
    )
