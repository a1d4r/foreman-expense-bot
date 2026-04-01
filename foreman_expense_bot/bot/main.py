import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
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

    try:
        await dp.start_polling(bot)
    finally:
        logger.info("Shutting down bot")
        try:
            await container.close()
        finally:
            await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
