"""Тесты планировщика: напоминание 12 ч и автозакрытие в 23:59."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.bot.services.scheduler import (
    AUTO_CLOSE_HOUR,
    AUTO_CLOSE_MINUTE,
    REMINDER_HOURS,
    setup_scheduler,
)


def test_setup_scheduler_returns_scheduler() -> None:
    """setup_scheduler возвращает настроенный AsyncIOScheduler."""
    scheduler = setup_scheduler()
    assert scheduler is not None


def test_scheduler_has_two_jobs() -> None:
    """Планировщик содержит две задачи: напоминание и автозакрытие."""
    scheduler = setup_scheduler()
    jobs = scheduler.get_jobs()
    assert len(jobs) == 2
    job_ids = {job.id for job in jobs}
    assert "shift_reminder" in job_ids
    assert "shift_auto_close" in job_ids


def test_reminder_constants() -> None:
    """Константы напоминания и автозакрытия корректны."""
    assert REMINDER_HOURS == 12
    assert AUTO_CLOSE_HOUR == 23
    assert AUTO_CLOSE_MINUTE == 59


def test_local_timezone_is_new_york() -> None:
    """Локальная таймзона — America/New_York."""
    from zoneinfo import ZoneInfo

    from app.core.config import settings

    tz = ZoneInfo(settings.TIMEZONE)
    assert str(tz) == "America/New_York"


def test_auto_close_time_is_23_59_local() -> None:
    """Автозакрытие настроено на 23:59 локального времени."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("America/New_York")
    now = datetime.now(tz)
    target = now.replace(hour=AUTO_CLOSE_HOUR, minute=AUTO_CLOSE_MINUTE, second=0, microsecond=0)
    target_utc = target.astimezone(timezone.utc)

    assert target_utc.tzinfo == timezone.utc
    assert target_utc.hour in (3, 4)


def test_reminder_interval_is_30_minutes() -> None:
    """Интервал проверки напоминаний — 30 минут."""
    scheduler = setup_scheduler()
    jobs = scheduler.get_jobs()
    reminder_job = next(j for j in jobs if j.id == "shift_reminder")
    assert reminder_job.trigger.interval == timedelta(minutes=30)
