"""Планировщик: напоминание через 12 ч и автозакрытие смен в 23:59."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.bot.services.notifier import notify_shift_reminder
from app.core.config import settings
from app.core.timeutils import now_utc, utc_to_local
from app.db.models import ShiftStatus, Site, User, UserRole, WorkShift
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker

REMINDER_HOURS = 12
AUTO_CLOSE_HOUR = 23
AUTO_CLOSE_MINUTE = 59


def _local_tz() -> ZoneInfo:
    return ZoneInfo(settings.TIMEZONE)


async def _check_shifts_for_reminder() -> None:
    """Найти смены, длящиеся более 12 часов, и прислать напоминание менеджерам."""
    from aiogram import Bot

    async with async_session_maker() as session:
        cutoff = now_utc()
        result = await session.execute(
            select(WorkShift).where(
                WorkShift.status == ShiftStatus.ACTIVE,
                WorkShift.start_time <= cutoff,
            )
        )
        shifts = list(result.scalars().all())

        for shift in shifts:
            age_seconds = (cutoff - shift.start_time).total_seconds()
            if age_seconds >= REMINDER_HOURS * 3600:
                user_result = await session.execute(
                    select(User).where(User.id == shift.user_id)
                )
                user = user_result.scalar_one_or_none()
                if user is None:
                    continue

                site_result = await session.execute(
                    select(Site).where(Site.id == shift.site_id)
                )
                site = site_result.scalar_one_or_none()
                if site is None:
                    continue

                bot = Bot(token=settings.BOT_TOKEN)
                try:
                    await notify_shift_reminder(
                        bot,
                        user_full_name=user.full_name,
                        site_name=site.name,
                        hours=REMINDER_HOURS,
                    )
                finally:
                    await bot.session.close()


async def _auto_close_shifts() -> None:
    """Закрыть все активные смены в 23:59 локального времени."""
    from aiogram import Bot

    from app.services.shift_service import ShiftService

    local_tz = _local_tz()
    now_local = datetime.now(local_tz)
    target = now_local.replace(
        hour=AUTO_CLOSE_HOUR, minute=AUTO_CLOSE_MINUTE, second=0, microsecond=0
    )
    target_utc = target.astimezone(timezone.utc)

    async with async_session_maker() as session:
        result = await session.execute(
            select(WorkShift).where(
                WorkShift.status == ShiftStatus.ACTIVE,
                WorkShift.start_time <= target_utc,
            )
        )
        shifts = list(result.scalars().all())

        for shift in shifts:
            service = ShiftService(session)
            try:
                await service.close_shift(
                    shift_id=shift.id,
                    close_reason="auto_closed",
                )
            except ValueError:
                continue

        await session.commit()

        bot = Bot(token=settings.BOT_TOKEN)
        try:
            for shift in shifts:
                user_result = await session.execute(
                    select(User).where(User.id == shift.user_id)
                )
                user = user_result.scalar_one_or_none()
                if user is None:
                    continue

                site_result = await session.execute(
                    select(Site).where(Site.id == shift.site_id)
                )
                site = site_result.scalar_one_or_none()
                if site is None:
                    continue

                start_local = utc_to_local(shift.start_time)
                text = (
                    f"🔒 Смена автозакрыта в 23:59\n"
                    f"Сотрудник: {user.full_name}\n"
                    f"Объект: {site.name}\n"
                    f"Начало: {start_local:%d.%m.%Y %H:%M}\n"
                    f"Статус: auto_closed"
                )

                user_repo = UserRepository(session)
                users = await user_repo.list_all()
                for u in users:
                    if u.role in (UserRole.MANAGER, UserRole.ADMIN) and u.is_active:
                        try:
                            await bot.send_message(u.telegram_id, text)
                        except Exception:
                            pass
        finally:
            await bot.session.close()


def setup_scheduler() -> AsyncIOScheduler:
    """Создать и настроить планировщик задач."""
    scheduler = AsyncIOScheduler(timezone=str(_local_tz()))

    scheduler.add_job(
        _check_shifts_for_reminder,
        "interval",
        minutes=30,
        id="shift_reminder",
        replace_existing=True,
    )

    scheduler.add_job(
        _auto_close_shifts,
        "cron",
        hour=AUTO_CLOSE_HOUR,
        minute=AUTO_CLOSE_MINUTE,
        id="shift_auto_close",
        replace_existing=True,
    )

    return scheduler
