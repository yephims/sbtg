"""Сервис фотографий: сжатие и сохранение."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from PIL import Image


class PhotoService:
    def __init__(self, media_dir: str = "./media"):
        self.media_dir = media_dir

    def get_photo_path(self, *, site_id: int, dt: datetime | None = None, filename: str = "photo.jpg") -> str:
        """Путь к фото: media/{site_id}/{YYYY-MM-DD}/{filename}."""
        if dt is None:
            dt = datetime.now(timezone.utc)
        date_str = dt.strftime("%Y-%m-%d")
        return os.path.join(self.media_dir, str(site_id), date_str, filename)

    def compress_photo(self, *, source_path: str, target_path: str, max_size: int = 1600, quality: int = 85) -> str:
        """Сжать фото: ограничить сторону max_size, JPEG quality.

        Возвращает путь к сохранённому файлу.
        """
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        with Image.open(source_path) as img:
            img = img.convert("RGB")
            img.thumbnail((max_size, max_size), Image.LANCZOS)
            img.save(target_path, "JPEG", quality=quality, optimize=True)
        return target_path
