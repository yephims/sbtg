"""Middleware: проверка активности пользователя. Отказ при is_active=False."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message


class AuthMiddleware(BaseMiddleware):
    """Загружает пользователя из БД по telegram_id и проверяет is_active."""

    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        user_repo = data.get("user_repo")
        if user_repo is None:
            return await handler(event, data)

        telegram_id = event.from_user.id if event.from_user else None
        if telegram_id is None:
            return await handler(event, data)

        user = await user_repo.get_by_telegram_id(telegram_id)
        data["current_user"] = user

        if user is None:
            # Пользователь ещё не зарегистрирован — пропускаем (обработает /start)
            return await handler(event, data)

        if not user.is_active:
            if isinstance(event, Message):
                await event.answer("Вы заблокированы. Обратитесь к администратору.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Вы заблокированы.", show_alert=True)
            return None

        return await handler(event, data)
