"""Уведомления: отправка сообщений менеджерам о сменах."""

from __future__ import annotations

from aiogram import Bot

from app.db.models import UserRole


async def notify_managers(bot: Bot, text: str) -> None:
    """Отправить уведомление всем менеджерам и администраторам."""
    from app.db.repositories.user_repository import UserRepository
    from app.db.session import async_session_maker

    async with async_session_maker() as session:
        repo = UserRepository(session)
        users = await repo.list_all()
    for user in users:
        if user.role in (UserRole.MANAGER, UserRole.ADMIN) and user.is_active:
            try:
                await bot.send_message(user.telegram_id, text)
            except Exception:
                pass


async def notify_shift_summary(
    bot: Bot,
    *,
    user_full_name: str,
    site_name: str,
    start_time: str,
    end_time: str,
    description: str | None,
    photo_count: int,
) -> None:
    """Сводка менеджерам о завершённой смене."""
    text = (
        f"✅ Смена завершена\n"
        f"Сотрудник: {user_full_name}\n"
        f"Объект: {site_name}\n"
        f"Начало: {start_time}\n"
        f"Окончание: {end_time}\n"
        f"Описание: {description or '—'}\n"
        f"Фото: {photo_count} шт."
    )
    await notify_managers(bot, text)


async def notify_shift_started(
    bot: Bot,
    *,
    user_full_name: str,
    site_name: str,
    start_time: str,
) -> None:
    """Уведомление о начале смены."""
    text = (
        f"🟢 Смена начата\n"
        f"Сотрудник: {user_full_name}\n"
        f"Объект: {site_name}\n"
        f"Время начала: {start_time}"
    )
    await notify_managers(bot, text)


async def notify_shift_reminder(
    bot: Bot,
    *,
    user_full_name: str,
    site_name: str,
    hours: int,
) -> None:
    """Напоминание о смене, длящейся более указанного числа часов."""
    text = (
        f"⏰ Напоминание: смена длится уже {hours} часов\n"
        f"Сотрудник: {user_full_name}\n"
        f"Объект: {site_name}\n"
        f"Возможно, следует завершить смену."
    )
    await notify_managers(bot, text)


async def notify_shift_auto_closed(
    bot: Bot,
    *,
    user_full_name: str,
    site_name: str,
    start_time: str,
) -> None:
    """Уведомление об автозакрытии смены."""
    text = (
        f"🔒 Смена автозакрыта в 23:59\n"
        f"Сотрудник: {user_full_name}\n"
        f"Объект: {site_name}\n"
        f"Начало: {start_time}\n"
        f"Статус: auto_closed"
    )
    await notify_managers(bot, text)
