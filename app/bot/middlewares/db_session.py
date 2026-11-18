"""Middleware: загрузка пользователя из БД в данные обработчика."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker


class DbSessionMiddleware(BaseMiddleware):
    """Добавляет async сессию и репозиторий пользователя в данные."""

    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        async with async_session_maker() as session:
            data["session"] = session
            data["user_repo"] = UserRepository(session)
            return await handler(event, data)
