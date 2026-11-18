"""Middleware: сбор альбомов (media_group_id) за ~1 секунду."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Message


class AlbumMiddleware(BaseMiddleware):
    """Собирает сообщения с одинаковым media_group_id в один альбом.

    Ждёт ~1 секунду после последнего сообщения альбома, затем передаёт
    список сообщений в data["album"].
    """

    def __init__(self, album_latency: float = 1.0):
        self.album_latency = album_latency
        self._album_data: dict[str, list[Message]] = defaultdict(list)
        self._album_tasks: dict[str, asyncio.Task[None]] = {}

    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: dict[str, Any],
    ) -> Any:
        media_group_id = event.media_group_id
        if not media_group_id:
            return await handler(event, data)

        self._album_data[media_group_id].append(event)

        if media_group_id in self._album_tasks:
            self._album_tasks[media_group_id].cancel()

        task = asyncio.create_task(self._wait_and_deliver(media_group_id, handler, data))
        self._album_tasks[media_group_id] = task
        return None

    async def _wait_and_deliver(
        self,
        media_group_id: str,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        data: dict[str, Any],
    ) -> None:
        try:
            await asyncio.sleep(self.album_latency)
        except asyncio.CancelledError:
            return

        messages = self._album_data.pop(media_group_id, [])
        self._album_tasks.pop(media_group_id, None)

        if messages:
            data["album"] = messages
            first = messages[0]
            await handler(first, data)
