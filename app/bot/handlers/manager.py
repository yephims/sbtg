"""Обработчики меню менеджера."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import select

from app.bot.keyboards import BACK_BUTTON, role_menu_keyboard
from app.core.timeutils import utc_to_local
from app.db.models import Site, User, UserRole, WorkShift
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker

router = Router()


def _require_manager_or_admin(current_user) -> bool:
    return current_user is not None and current_user.role in (UserRole.MANAGER, UserRole.ADMIN)


@router.message(F.text == BACK_BUTTON)
async def back_to_main_menu(message: Message, state: FSMContext, current_user) -> None:
    """Возврат из меню менеджера в главное меню."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return
    await state.clear()
    await message.answer("Главное меню:", reply_markup=role_menu_keyboard(current_user))


@router.message(F.text == "🌐 Веб-панель")
async def cmd_web_panel(message: Message, current_user) -> None:
    """Ссылка на веб-панель."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return
    await message.answer("Используйте команду /panel для получения ссылки на веб-панель.")


@router.message(F.text == "👥 Кто на объектах")
async def who_on_sites(message: Message, current_user) -> None:
    """Кто сейчас на объектах (активные смены)."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return

    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shifts = await shift_repo.list_all()
        active = [s for s in shifts if s.closed_at is None]

        if not active:
            await message.answer("Нет активных смен.")
            return

        lines = ["👥 Активные смены:"]
        for s in active:
            user_result = await session.execute(
                select(User).where(User.id == s.user_id)
            )
            user = user_result.scalar_one_or_none()
            site_result = await session.execute(
                select(Site).where(Site.id == s.site_id)
            )
            site = site_result.scalar_one_or_none()
            start_local = utc_to_local(s.start_time)
            lines.append(
                f"• {user.full_name if user else '?'} — "
                f"{site.name if site else '?'}, "
                f"с {start_local:%d.%m %H:%M}"
            )

    await message.answer("\n".join(lines))


@router.message(F.text == "🏗️ Объекты")
async def list_sites(message: Message, current_user) -> None:
    """Список объектов."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        sites = await site_repo.list_all()

        if not sites:
            await message.answer("Объекты не найдены.")
            return

        lines = ["🏗️ Объекты:"]
        for site in sites:
            status = "✅" if site.is_active else "❌"
            lines.append(f"{status} {site.name} — {site.address or 'без адреса'}")

    await message.answer("\n".join(lines))


@router.message(F.text == "📊 Отчёт")
async def shift_report(message: Message, current_user) -> None:
    """Отправить xlsx-табель за текущий месяц."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return

    import os
    from datetime import datetime, timezone

    from aiogram.types import FSInputFile

    from app.services.report_service import ReportService

    now = datetime.now(timezone.utc)
    year = now.year
    month = now.month

    async with async_session_maker() as session:
        service = ReportService(session)
        xlsx_bytes = await service.generate_timesheet(
            year=year,
            month=month,
        )

    path = f"timesheet_{year}_{month:02d}.xlsx"
    with open(path, "wb") as f:
        f.write(xlsx_bytes)

    await message.answer_document(
        FSInputFile(path),
        caption=f"Табель за {month:02d}.{year}",
    )
    os.remove(path)


@router.message(F.text == "📸 Фото")
async def shift_photos(message: Message, current_user) -> None:
    """Список фото смен."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return

    async with async_session_maker() as session:
        from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
        photo_repo = ShiftPhotoRepository(session)

        # Get recent shifts with photos
        from sqlalchemy import select
        result = await session.execute(select(WorkShift).order_by(WorkShift.created_at.desc()).limit(10))
        shifts = list(result.scalars().all())

        lines = ["📸 Последние фото смен:"]
        for shift in shifts:
            photos = await photo_repo.get_by_shift(shift.id)
            if photos:
                user_result = await session.execute(
                    select(User).where(User.id == shift.user_id)
                )
                user = user_result.scalar_one_or_none()
                lines.append(
                    f"• Смена #{shift.id}: {user.full_name if user else '?'} — {len(photos)} фото"
                )

    await message.answer("\n".join(lines))


@router.message(F.text == "👷 Работники")
async def list_workers(message: Message, current_user) -> None:
    """Список работников."""
    if not _require_manager_or_admin(current_user):
        await message.answer("Доступно только менеджерам и администраторам.")
        return

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        users = await user_repo.list_all()
        workers = [u for u in users if u.role == UserRole.WORKER]

        if not workers:
            await message.answer("Работники не найдены.")
            return

        lines = ["👷 Работники:"]
        for u in workers:
            status = "✅" if u.is_active else "❌"
            approved = "✅" if u.is_approved else "⏳"
            lines.append(f"{status} {approved} {u.full_name} (ID: {u.telegram_id})")

    await message.answer("\n".join(lines))
