import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
from loguru import logger

from foreman_expense_bot.bot.middlewares import AuthMiddleware
from foreman_expense_bot.config import get_settings
from foreman_expense_bot.db import async_session_factory


def create_bot() -> Bot:
    settings = get_settings()
    return Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def create_dispatcher() -> Dispatcher:
    settings = get_settings()
    storage = RedisStorage.from_url(settings.redis_url)
    dp = Dispatcher(storage=storage)

    auth = AuthMiddleware(
        foreman_telegram_ids=set(settings.foreman_telegram_ids),
        session_factory=async_session_factory,
    )
    dp.update.outer_middleware(auth)

    return dp


async def main() -> None:
    bot = create_bot()
    dp = create_dispatcher()
    await dp.start_polling(bot)


if __name__ == "__main__":
    logger.info("Starting bot")
    asyncio.run(main())
