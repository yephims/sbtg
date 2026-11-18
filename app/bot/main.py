"""Главный файл бота: диспетчер, роутеры, точка входа."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers import admin, manager, panel, shift, start
from app.bot.middlewares.album import AlbumMiddleware
from app.bot.middlewares.auth import AuthMiddleware
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.bot.middlewares.double_click import DoubleClickMiddleware
from app.bot.services.scheduler import setup_scheduler
from app.core.config import settings
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)


def build_dispatcher() -> Dispatcher:
    """Собрать диспетчер с роутерами и middleware."""
    storage: MemoryStorage
    if settings.FSM_STORAGE == "redis":
        from aiogram.fsm.storage.redis import RedisStorage

        storage = RedisStorage.from_url(settings.DATABASE_URL.replace("+asyncpg", ""))
    else:
        storage = MemoryStorage()

    dp = Dispatcher(storage=storage)

    dp.include_router(start.router)
    dp.include_router(shift.router)
    dp.include_router(panel.router)
    dp.include_router(admin.router)
    dp.include_router(manager.router)

    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())
    dp.message.middleware(AlbumMiddleware())
    dp.message.middleware(AuthMiddleware())
    dp.callback_query.middleware(AuthMiddleware())
    dp.callback_query.middleware(DoubleClickMiddleware())

    return dp


async def main() -> None:
    """Точка входа бота (long polling)."""
    setup_logging()
    logger.info("Starting bot...")

    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher()

    scheduler = setup_scheduler()
    scheduler.start()

    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
