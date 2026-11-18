"""Скачивание фото из Telegram и сохранение на диск."""

from __future__ import annotations

import asyncio
import tempfile
from datetime import datetime
from pathlib import Path

from aiogram import Bot

from app.core.config import settings
from app.core.timeutils import now_utc
from app.services.photo_service import PhotoService


def _photo_service() -> PhotoService:
    return PhotoService(media_dir=settings.MEDIA_DIR)


async def download_and_store_photo(
    *,
    bot: Bot,
    file_id: str,
    site_id: int,
    dt: datetime | None = None,
) -> str:
    """Скачать фото из Telegram, сжать и сохранить в media/.

    Возвращает путь к сохранённому файлу.
    """
    service = _photo_service()
    moment = dt or now_utc()
    target_path = service.get_photo_path(
        site_id=site_id,
        dt=moment,
        filename=f"{file_id[:12]}.jpg",
    )
    Path(target_path).parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        source_path = str(Path(tmp_dir) / "source.jpg")
        await bot.download(file_id, destination=source_path)
        await asyncio.to_thread(
            service.compress_photo,
            source_path=source_path,
            target_path=target_path,
        )

    return target_path
