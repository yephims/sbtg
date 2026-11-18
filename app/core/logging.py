"""Логирование через loguru. Секреты не попадают в логи."""

from __future__ import annotations

import sys

from loguru import logger

from app.core.config import settings


class SecretFilter:
    """Фильтр, маскирующий секреты в сообщениях лога."""

    SECRET_VALUES: set[str] = {
        settings.BOT_TOKEN,
        settings.SECRET_KEY,
    }

    def __call__(self, record: dict) -> bool:
        message = record["message"]
        for secret in self.SECRET_VALUES:
            if secret and secret in message:
                message = message.replace(secret, "***SECRET***")
        record["message"] = message
        return True


def setup_logging() -> None:
    logger.remove()
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>",
        level=settings.LOG_LEVEL,
        filter=SecretFilter(),
        enqueue=True,
    )
    logger.add(
        "logs/app.log",
        rotation="10 MB",
        retention="7 days",
        level=settings.LOG_LEVEL,
        filter=SecretFilter(),
        enqueue=True,
    )


__all__ = ["logger", "setup_logging"]
