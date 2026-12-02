"""Логирование через loguru. Секреты не попадают в логи."""

from __future__ import annotations

import logging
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


class InterceptHandler(logging.Handler):
    """Перенаправить записи stdlib-логирования (aiogram и др.) в loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        """Передать запись в loguru с сохранением уровня и стека."""
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = logging.currentframe(), 2
        while frame is not None and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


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

    logging.basicConfig(
        handlers=[InterceptHandler()],
        level=settings.LOG_LEVEL,
        force=True,
    )
    for name in ("aiogram", "aiogram.event", "sqlalchemy.engine", "apscheduler"):
        stdlib_logger = logging.getLogger(name)
        stdlib_logger.handlers = [InterceptHandler()]
        stdlib_logger.propagate = False


__all__ = ["InterceptHandler", "logger", "setup_logging"]
