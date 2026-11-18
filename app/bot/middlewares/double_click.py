"""Middleware: защита от двойных нажатий на callback-кнопки."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery


class DoubleClickMiddleware(BaseMiddleware):
    """Игнорирует повторные нажатия на ту же callback-кнопку в короткое время."""

    def __init__(self, cooldown: float = 1.0):
        self.cooldown = cooldown
        self._last_click: dict[tuple[int, str], float] = {}

    async def __call__(
        self,
        handler: Callable[[CallbackQuery, dict[str, Any]], Awaitable[Any]],
        event: CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        user_id = event.from_user.id if event.from_user else 0
        callback_data = event.data or ""
        key = (user_id, callback_data)
        now = time.monotonic()

        last = self._last_click.get(key, 0)
        if now - last < self.cooldown:
            await event.answer()
            return None

        self._last_click[key] = now
        return await handler(event, data)
