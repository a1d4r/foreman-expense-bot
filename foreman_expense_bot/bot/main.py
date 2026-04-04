import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, BotCommandScopeChat
from dishka.integrations.aiogram import setup_dishka
from loguru import logger

from foreman_expense_bot.bot.handlers import (
    balance_router,
    expenses_router,
    helpers_router,
    objects_router,
    projects_router,
    start_router,
    transfers_router,
)
from foreman_expense_bot.bot.middlewares import AuthMiddleware
from foreman_expense_bot.config import get_settings
from foreman_expense_bot.di import create_container
from foreman_expense_bot.logging import setup_logging
from foreman_expense_bot.observability import setup_observability
from foreman_expense_bot.types import TelegramId


async def main() -> None:
    settings = get_settings()
    setup_logging(settings)
    setup_observability(settings)

    logger.info("Starting bot")

    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    storage = RedisStorage.from_url(settings.redis_url)
    dp = Dispatcher(storage=storage)

    dp.include_router(start_router)
    dp.include_router(projects_router)
    dp.include_router(objects_router)
    dp.include_router(transfers_router)
    dp.include_router(helpers_router)
    dp.include_router(balance_router)
    dp.include_router(expenses_router)

    container = create_container(settings)
    setup_dishka(container, router=dp, auto_inject=True)

    auth = AuthMiddleware(foreman_telegram_ids=set(settings.foreman_telegram_ids))
    dp.update.outer_middleware(auth)

    await _set_bot_commands(bot, settings.foreman_telegram_ids)

    try:
        await dp.start_polling(bot)
    finally:
        logger.info("Shutting down bot")
        try:
            await container.close()
        finally:
            await bot.session.close()


async def _set_bot_commands(bot: Bot, foreman_ids: list[TelegramId]) -> None:
    """Register bot command menus: default for helpers, extended for foremen."""
    helper_commands = [
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="objects", description="Список объектов"),
        BotCommand(command="transfer", description="Записать перевод"),
        BotCommand(command="balance", description="Остаток по объекту"),
    ]
    foreman_commands = [
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="new", description="Создать новый объект"),
        BotCommand(command="objects", description="Список объектов"),
        BotCommand(command="transfer", description="Записать перевод"),
        BotCommand(command="balance", description="Остаток по объекту"),
        BotCommand(command="helpers", description="Управление помощниками"),
        BotCommand(command="archive", description="Архивировать объект"),
        BotCommand(command="archived", description="Архивные объекты"),
    ]

    # Default menu — for helpers and unknown users
    await bot.set_my_commands(helper_commands)

    # Extended menu — per foreman chat
    for foreman_id in foreman_ids:
        try:
            await bot.set_my_commands(
                foreman_commands, scope=BotCommandScopeChat(chat_id=foreman_id)
            )
        except TelegramBadRequest:
            logger.warning(
                "Cannot set commands for foreman {}: chat not found (user hasn't messaged the bot yet)",
                foreman_id,
            )

    logger.info("Bot commands registered for {} foreman(s)", len(foreman_ids))


if __name__ == "__main__":
    asyncio.run(main())
