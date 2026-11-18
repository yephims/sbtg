"""Работа со временем: UTC в БД, America/New_York в интерфейсе."""

from __future__ import annotations

from datetime import datetime, timezone  # noqa: UP017
from zoneinfo import ZoneInfo

from app.core.config import settings


def now_utc() -> datetime:
    """Текущее время в UTC с временной зоной (timezone-aware)."""
    return datetime.now(timezone.utc)  # noqa: UP017


def utc_to_local(dt: datetime) -> datetime:
    """Перевести время в UTC на локальную таймзону из конфига."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  # noqa: DTZ001, UP017
    return dt.astimezone(ZoneInfo(settings.TIMEZONE))


def local_to_utc(dt: datetime) -> datetime:
    """Перевести локальное время в UTC."""
    tz = ZoneInfo(settings.TIMEZONE)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(timezone.utc)  # noqa: UP017


def ensure_utc(dt: datetime) -> datetime:
    """Гарантировать, что время timezone-aware в UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: DTZ001, UP017
    return dt.astimezone(timezone.utc)  # noqa: UP017


def format_local(dt: datetime, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """Отформатировать время в локальной таймзоне для интерфейса."""
    return utc_to_local(dt).strftime(fmt)
