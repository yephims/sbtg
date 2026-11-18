"""Админ-функции: пользователи, роли, объекты, смены, веб-панель."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, select

from app.bot.handlers.panel import cmd_panel
from app.bot.keyboards import (
    admin_menu_keyboard,
    admin_shift_list_keyboard,
    admin_shift_period_keyboard,
    admin_shift_site_keyboard,
    back_keyboard,
    role_selection_keyboard,
    shift_details_keyboard,
    shift_list_keyboard,
    shift_period_keyboard,
    site_action_keyboard,
    site_management_keyboard,
    user_action_keyboard,
    user_roles_keyboard,
    users_list_keyboard,
)
from app.bot.states import AdminStates
from app.core.timeutils import now_utc, utc_to_local
from app.db.models import Site, User, UserRole, WorkShift
from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker

router = Router()


def _require_admin(current_user: User | None) -> bool:
    return current_user is not None and current_user.role == UserRole.ADMIN


class AdminService:
    """Админ-сервис для смены роли и блокировки."""

    def __init__(self, session):
        self.session = session
        self.user_repo = UserRepository(session)
        self.shift_repo = ShiftRepository(session)

    async def set_user_role(self, *, target_user_id: int, role: str, admin_user_id: int):
        if target_user_id == admin_user_id:
            raise ValueError("Нельзя изменить свою роль")
        user = await self.user_repo.get_by_id(target_user_id)
        if user is None:
            raise ValueError("User not found")
        await self.user_repo.set_role(target_user_id, role)
        await self.session.commit()
        return user

    async def set_hourly_rate(self, *, target_user_id: int, rate: float, admin_user_id: int):
        if target_user_id == admin_user_id:
            raise ValueError("Нельзя изменить свою ставку")
        user = await self.user_repo.get_by_id(target_user_id)
        if user is None:
            raise ValueError("User not found")
        await self.user_repo.set_hourly_rate(target_user_id, rate)
        await self.session.commit()
        return user

    async def block_user(self, *, target_user_id: int, admin_user_id: int):
        if target_user_id == admin_user_id:
            raise ValueError("Нельзя заблокировать себя")
        user = await self.user_repo.get_by_id(target_user_id)
        if user is None:
            raise ValueError("User not found")
        if not user.is_active:
            raise ValueError("User already inactive")

        if user.role == UserRole.ADMIN:
            result = await self.session.execute(
                select(func.count(User.id)).where(
                    User.role == UserRole.ADMIN,
                    User.is_active == True,  # noqa: E712
                )
            )
            admin_count = result.scalar() or 0
            if admin_count <= 1:
                raise ValueError("Нельзя заблокировать последнего активного администратора")

        user.is_active = False
        now = now_utc()

        result = await self.session.execute(
            select(WorkShift).where(
                WorkShift.user_id == target_user_id,
                WorkShift.closed_at.is_(None),
            )
        )
        shifts = list(result.scalars().all())
        for shift in shifts:
            await self.shift_repo.close(
                shift,
                end_time=now,
                closed_at=now,
                close_reason="auto_closed_by_user_block",
                status="auto_closed",
            )

        await self.session.commit()
        return user, len(shifts)


@router.message(Command("admin"))
@router.message(F.text == "🔙 Назад")
async def admin_menu(message: Message, state: FSMContext, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return
    await state.clear()
    await message.answer("Админ-меню:", reply_markup=admin_menu_keyboard())


@router.message(F.text == "🕒 Активные смены")
async def admin_active_shifts(message: Message, current_user: User | None) -> None:
    """Показать активные смены (кто сейчас работает)."""
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return

    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shifts = await shift_repo.list_all()
        active = [s for s in shifts if s.closed_at is None]

    if not active:
        await message.answer("Нет активных смен.", reply_markup=admin_menu_keyboard())
        return

    lines = ["🕒 Активные смены:"]
    for s in active:
        async with async_session_maker() as session2:
            user_result = await session2.execute(
                select(User).where(User.id == s.user_id)
            )
            user = user_result.scalar_one_or_none()
            site_result = await session2.execute(
                select(Site).where(Site.id == s.site_id)
            )
            site = site_result.scalar_one_or_none()
            start_local = utc_to_local(s.start_time)
            lines.append(
                f"• {user.full_name if user else '?'} — "
                f"{site.name if site else '?'}, с {start_local:%d.%m %H:%M}"
            )

    await message.answer("\n".join(lines), reply_markup=admin_menu_keyboard())


# --- Пользователи ---

@router.message(F.text == "👥 Пользователи")
async def manage_users(message: Message, current_user: User | None, state: FSMContext) -> None:
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return
    await state.clear()
    await message.answer(
        "Выберите категорию пользователей:",
        reply_markup=user_roles_keyboard(),
    )


@router.callback_query(F.data == "admin:users:back:roles")
async def admin_users_back_to_roles(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "Выберите категорию пользователей:",
        reply_markup=user_roles_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:users:role:"))
async def admin_users_by_role(callback: CallbackQuery, state: FSMContext) -> None:
    role = callback.data.split(":")[3]
    await state.update_data(users_back_role=role)

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        users = await user_repo.list_all()
        filtered = [u for u in users if u.role == role and u.is_active]

    if not filtered:
        await callback.message.edit_text(
            f"Активных пользователей с ролею {role} не найдено.",
            reply_markup=user_roles_keyboard(),
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"Активные пользователи ({role}):",
        reply_markup=users_list_keyboard(filtered, f"admin:users:back:role:{role}"),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:users:requests")
async def admin_users_requests(callback: CallbackQuery, state: FSMContext) -> None:
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        users = await user_repo.list_all()
        pending = [u for u in users if not u.is_approved and u.is_active]

    if not pending:
        await callback.message.edit_text(
            "Нет ожидающих подтверждения пользователей.",
            reply_markup=user_roles_keyboard(),
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        "Запросы на подтверждение:",
        reply_markup=users_list_keyboard(pending, "admin:users:back:roles"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:users:back:role:"))
async def admin_users_back_to_role_list(callback: CallbackQuery) -> None:
    role = callback.data.split(":")[4]
    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        users = await user_repo.list_all()
        filtered = [u for u in users if u.role == role and u.is_active]

    await callback.message.edit_text(
        f"Активные пользователи ({role}):",
        reply_markup=users_list_keyboard(filtered, f"admin:users:back:role:{role}"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:users:view:"))
async def admin_users_view(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = int(callback.data.split(":")[3])

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(user_id)
        if user is None:
            await callback.answer("Пользователь не найден.", show_alert=True)
            return

        active_emoji = "✅" if user.is_active else "❌"
        approved_emoji = "✅" if user.is_approved else "❌"
        await callback.message.edit_text(
            f"Пользователь: {user.full_name}\n"
            f"Телеграм ID: {user.telegram_id}\n"
            f"Внутренний ID: {user.id}\n"
            f"Роль: {user.role}\n"
            f"Ставка: ${float(user.hourly_rate):.2f}/ч\n"
            f"Активен: {active_emoji}\n"
            f"Подтвержден: {approved_emoji}\n\n"
            f"Выберите действие:",
            reply_markup=user_action_keyboard(user.id),
        )
    await callback.answer()


# --- Роль пользователя ---

@router.callback_query(F.data.startswith("admin:role:"))
async def admin_change_role(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await callback.answer("Доступно только администраторам.", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=user_id, action="role")
    await callback.message.edit_text("Выберите новую роль:", reply_markup=role_selection_keyboard(user_id))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:set_role:"))
async def admin_set_role_button(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await callback.answer("Доступно только администраторам.", show_alert=True)
        return
    parts = callback.data.split(":")
    new_role = parts[2]
    target_user_id = int(parts[3])

    async with async_session_maker() as session:
        service = AdminService(session)
        try:
            await service.set_user_role(
                target_user_id=target_user_id,
                role=new_role,
                admin_user_id=current_user.id,
            )
            await callback.message.edit_text(f"Роль пользователя {target_user_id} изменена на {new_role}.")
        except ValueError as e:
            await callback.answer(str(e), show_alert=True)
            return
    await state.clear()
    await callback.answer()


# --- Блокировка пользователя ---

@router.callback_query(F.data.startswith("admin:block:"))
async def admin_block_user(callback: CallbackQuery, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await callback.answer("Доступно только администраторам.", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])

    async with async_session_maker() as session:
        service = AdminService(session)
        try:
            user, closed_count = await service.block_user(
                target_user_id=user_id,
                admin_user_id=current_user.id,
            )
            await callback.message.edit_text(
                f"✅ Пользователь {user.full_name} заблокирован.\n"
                f"Закрыто смен: {closed_count}"
            )
        except ValueError as e:
            await callback.answer(str(e), show_alert=True)
            return
    await callback.answer()


@router.callback_query(F.data == "admin:cancel")
async def admin_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Отменено.")
    await callback.answer()


# --- Ставка работника ---

@router.callback_query(F.data.startswith("admin:rate:"))
async def admin_set_rate(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await callback.answer("Доступно только администраторам.", show_alert=True)
        return
    user_id = int(callback.data.split(":")[2])
    await state.update_data(target_user_id=user_id)
    await state.set_state(AdminStates.waiting_for_hourly_rate)
    await callback.message.edit_text(
        "Введите новую ставку за час (USD):\n"
        "Текущая ставка будет обновлена после ввода.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(
                    text="🔙 Назад", callback_data=f"admin:users:view:{user_id}"
                )
            ]]
        ),
    )
    await callback.answer()


@router.message(AdminStates.waiting_for_hourly_rate)
async def process_hourly_rate(message: Message, state: FSMContext, current_user: User | None) -> None:
    text = message.text.strip()
    if text == "🔙 Назад":
        await state.clear()
        await message.answer("Админ-меню:", reply_markup=admin_menu_keyboard())
        return

    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        await state.clear()
        return

    try:
        rate = float(text.replace(",", "."))
    except ValueError:
        await message.answer("Некорректное значение. Введите число, например 150.50")
        return

    if rate < 0:
        await message.answer("Ставка должна быть >= 0.")
        return

    data = await state.get_data()
    target_user_id = data.get("target_user_id")

    async with async_session_maker() as session:
        service = AdminService(session)
        try:
            user = await service.set_hourly_rate(
                target_user_id=target_user_id,
                rate=rate,
                admin_user_id=current_user.id,
            )
        except ValueError as e:
            await message.answer(str(e))
            await state.clear()
            return

    await state.clear()
    await message.answer(
        f"Ставка для {user.full_name} установлена: ${rate:.2f}/ч",
        reply_markup=admin_menu_keyboard(),
    )


# --- Смены пользователя ---

@router.callback_query(F.data.startswith("admin:shifts:user:"))
async def admin_user_shifts(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = int(callback.data.split(":")[3])
    await state.update_data(shifts_user_id=user_id)
    await callback.message.edit_text(
        "Выберите период смен:",
        reply_markup=shift_period_keyboard(user_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shift_period:"))
async def admin_shift_period(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    period = parts[2]
    user_id = int(parts[3])

    now = datetime.now(timezone.utc)

    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        period_label = "Сегодня"
    elif period == "week":
        start = now - timedelta(days=now.weekday())
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        period_label = "Эта неделя"
    elif period == "last_week":
        start = now - timedelta(days=now.weekday() + 7)
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        period_label = "Прошлая неделя"
    else:
        await callback.answer("Неизвестный период.", show_alert=True)
        return

    async with async_session_maker() as session:
        result = await session.execute(
            select(WorkShift).where(
                WorkShift.user_id == user_id,
                WorkShift.start_time >= start,
                WorkShift.start_time < end,
            ).order_by(WorkShift.start_time.desc())
        )
        shifts = list(result.scalars().all())

    if not shifts:
        await callback.message.edit_text(
            f"Смены за {period_label} не найдены.",
            reply_markup=shift_period_keyboard(user_id),
        )
        await callback.answer()
        return

    lines = [f"Смены за {period_label}:"]
    for s in shifts:
        async with async_session_maker() as session2:
            site_result = await session2.execute(
                select(Site).where(Site.id == s.site_id)
            )
            site = site_result.scalar_one_or_none()

        start_local = utc_to_local(s.start_time)
        if s.end_time:
            hours = round((s.end_time - s.start_time).total_seconds() / 3600, 1)
        else:
            hours = None

        lines.append(
            f"\n• {start_local:%d.%m %H:%M} — {site.name if site else '?'}"
        )
        if hours is not None:
            lines.append(f"  Часов: {hours} ч.")
        if s.description:
            lines.append(f"  Комментарий: {s.description}")

    if not shifts:
        await callback.message.edit_text(
            f"Смены за {period_label} не найдены.",
            reply_markup=shift_period_keyboard(user_id),
        )
        await callback.answer()
        return

    # Build shift list with buttons
    from app.bot.keyboards import shift_list_keyboard
    await callback.message.edit_text(
        f"Смены за {period_label}:",
        reply_markup=shift_list_keyboard(shifts, user_id),
    )
    await callback.answer()


# --- Админ: просмотр смен по объектам и периодам ---

@router.message(F.text == "🕒 Смены")
async def admin_shifts_site_selection(message: Message, current_user: User | None) -> None:
    """Админ выбирает объект для просмотра смен."""
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        sites = await site_repo.list_all()

    await message.answer(
        "Выберите объект для просмотра смен:",
        reply_markup=admin_shift_site_keyboard(sites),
    )


@router.callback_query(F.data == "admin:shifts:site:all")
async def admin_shifts_all_sites(callback: CallbackQuery) -> None:
    """Выбрать все объекты — показать периоды."""
    await callback.message.edit_text(
        "Выберите период смен (все объекты):",
        reply_markup=admin_shift_period_keyboard("all"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shifts:site:"))
async def admin_shifts_site_selected(callback: CallbackQuery) -> None:
    """Выбран объект — показать периоды."""
    site_id = callback.data.split(":")[3]
    await callback.message.edit_text(
        f"Выберите период смен (объект ID: {site_id}):",
        reply_markup=admin_shift_period_keyboard(site_id),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:shifts:back:sites")
async def admin_shifts_back_to_sites(callback: CallbackQuery) -> None:
    """Вернуться к выбору объектов."""
    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        sites = await site_repo.list_all()
    await callback.message.edit_text(
        "Выберите объект для просмотра смен:",
        reply_markup=admin_shift_site_keyboard(sites),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shifts:period:"))
async def admin_shifts_period_selected(callback: CallbackQuery) -> None:
    """Показать список смен за период и объект."""
    parts = callback.data.split(":")
    period = parts[3]
    site_id = parts[4]

    now = datetime.now(timezone.utc)

    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        period_label = "Сегодня"
    elif period == "week":
        start = now - timedelta(days=now.weekday())
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        period_label = "Эта неделя"
    elif period == "last_week":
        start = now - timedelta(days=now.weekday() + 7)
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        period_label = "Прошлая неделя"
    else:
        await callback.answer("Неверный период.", show_alert=True)
        return

    async with async_session_maker() as session:
        stmt = select(WorkShift).where(
            WorkShift.start_time >= start,
            WorkShift.start_time < end,
        ).order_by(WorkShift.start_time.desc())
        if site_id != "all":
            stmt = stmt.where(WorkShift.site_id == int(site_id))
        result = await session.execute(stmt)
        shifts = list(result.scalars().all())

    if not shifts:
        await callback.message.edit_text(
            f"Смены за {period_label} не найдены.",
            reply_markup=admin_shift_period_keyboard(site_id),
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"Смены за {period_label}:",
        reply_markup=admin_shift_list_keyboard(shifts, site_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shifts:back:period:"))
async def admin_shifts_back_to_period(callback: CallbackQuery) -> None:
    """Вернуться к выбору периода."""
    site_id = callback.data.split(":")[4]
    await callback.message.edit_text(
        f"Выберите период смен (объект ID: {site_id}):",
        reply_markup=admin_shift_period_keyboard(site_id),
    )
    await callback.answer()


# --- Управление объектами ---

@router.message(F.text == "🔧 Управление объектами")
async def site_management(message: Message, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        sites = await site_repo.list_all()

    await message.answer(
        "Управление объектами:",
        reply_markup=site_management_keyboard(sites),
    )


@router.callback_query(F.data == "admin:back")
async def admin_site_back(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Админ-меню:")
    await callback.answer()


@router.callback_query(F.data == "admin:site_add")
async def admin_site_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.waiting_for_site_name)
    await callback.message.edit_text("Введите название объекта:")
    await callback.answer()


@router.callback_query(F.data.startswith("admin:site_edit:"))
async def admin_site_edit(callback: CallbackQuery, state: FSMContext) -> None:
    site_id = int(callback.data.split(":")[3])
    await state.update_data(editing_site_id=site_id)

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        site = await site_repo.get_by_id(site_id)
        if site is None:
            await callback.answer("Объект не найден.", show_alert=True)
            return

    await callback.message.edit_text(
        f"Объект: {site.name}\nАдрес: {site.address or 'без адреса'}",
        reply_markup=site_action_keyboard(site_id, site.is_active),
    )
    await callback.answer()


@router.callback_query(F.data == "admin:site_back")
async def admin_site_back_list(callback: CallbackQuery) -> None:
    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        sites = await site_repo.list_all()
    await callback.message.edit_text(
        "Управление объектами:",
        reply_markup=site_management_keyboard(sites),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:site_edit_name:"))
async def admin_site_edit_name(callback: CallbackQuery, state: FSMContext) -> None:
    site_id = int(callback.data.split(":")[3])
    await state.update_data(editing_site_id=site_id, field="name")
    await state.set_state(AdminStates.waiting_for_site_value)
    await callback.message.edit_text("Введите новое название объекта:")
    await callback.answer()


@router.callback_query(F.data.startswith("admin:site_edit_address:"))
async def admin_site_edit_address(callback: CallbackQuery, state: FSMContext) -> None:
    site_id = int(callback.data.split(":")[3])
    await state.update_data(editing_site_id=site_id, field="address")
    await state.set_state(AdminStates.waiting_for_site_value)
    await callback.message.edit_text("Введите новый адрес объекта:")
    await callback.answer()


@router.callback_query(F.data.startswith("admin:site_toggle:"))
async def admin_site_toggle(callback: CallbackQuery, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await callback.answer("Доступно только администраторам.", show_alert=True)
        return
    site_id = int(callback.data.split(":")[3])

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        site = await site_repo.get_by_id(site_id)
        if site is None:
            await callback.answer("Объект не найден.", show_alert=True)
            return
        site.is_active = not site.is_active
        await session.commit()

    status_text = "активен" if site.is_active else "архивирован"
    await callback.message.edit_text(
        f"Статус объекта '{site.name}' изменен на '{status_text}'."
    )
    await callback.answer()


@router.message(AdminStates.waiting_for_site_name)
async def process_site_name(message: Message, state: FSMContext, current_user: User | None) -> None:
    text = message.text.strip()
    if text == "🔙 Назад":
        await state.clear()
        await message.answer("Админ-меню:", reply_markup=admin_menu_keyboard())
        return

    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        await state.clear()
        return

    name = text
    await state.update_data(site_name=name)
    await state.set_state(AdminStates.waiting_for_site_address)
    await message.answer("Введите адрес объекта:", reply_markup=back_keyboard())


@router.message(AdminStates.waiting_for_site_address)
async def process_site_address(message: Message, state: FSMContext, current_user: User | None) -> None:
    text = message.text.strip()
    if text == "🔙 Назад":
        await state.set_state(AdminStates.waiting_for_site_name)
        await message.answer("Введите название объекта:", reply_markup=back_keyboard())
        return

    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        await state.clear()
        return

    data = await state.get_data()
    name = data.get("site_name")
    address = text

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        site = await site_repo.create(name=name, address=address)
        await session.commit()

    await state.clear()
    await message.answer(f"Объект '{name}' создан (ИД: {site.id}).", reply_markup=admin_menu_keyboard())


@router.message(AdminStates.waiting_for_site_value)
async def process_site_value(message: Message, state: FSMContext, current_user: User | None) -> None:
    text = message.text.strip()
    if text == "🔙 Назад":
        data = await state.get_data()
        site_id = data.get("editing_site_id")
        async with async_session_maker() as session:
            site_repo = SiteRepository(session)
            site = await site_repo.get_by_id(site_id)
        if site:
            address_text = site.address or "без адреса"
            await message.answer(
                f"Объект: {site.name}\nАдрес: {address_text}",
                reply_markup=site_action_keyboard(site.id, site.is_active),
            )
        await state.clear()
        return

    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        await state.clear()
        return

    data = await state.get_data()
    site_id = data.get("editing_site_id")
    field = data.get("field")

    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        site = await site_repo.get_by_id(site_id)
        if site is None:
            await message.answer("Объект не найден.")
            await state.clear()
            return
        setattr(site, field, text)
        await session.commit()

    await state.clear()
    await message.answer(
        f"Объект '{site.name}' обновлен.",
        reply_markup=admin_menu_keyboard(),
    )


# --- Детали смены и фото ---

@router.callback_query(F.data.startswith("admin:shift:view:"))
async def admin_shift_view(callback: CallbackQuery) -> None:
    shift_id = int(callback.data.split(":")[3])

    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shift = await shift_repo.get_by_id(shift_id)
        if shift is None:
            await callback.answer("Смена не найдена.", show_alert=True)
            return

        photo_repo = ShiftPhotoRepository(session)
        photos = await photo_repo.get_by_shift(shift_id)

        site_result = await session.execute(
            select(Site).where(Site.id == shift.site_id)
        )
        site = site_result.scalar_one_or_none()

    start_local = utc_to_local(shift.start_time)
    if shift.end_time:
        hours = round((shift.end_time - shift.start_time).total_seconds() / 3600, 1)
    else:
        hours = None

    text = (
        f"Смена #{shift.id}\n"
        f"Объект: {site.name if site else '?'}\n"
        f"Дата: {start_local:%d.%m.%Y %H:%M}\n"
    )
    if hours is not None:
        text += f"Часов: {hours} ч.\n"
    if shift.description:
        text += f"Комментарий: {shift.description}\n"
    if photos:
        text += f"\nФото: {len(photos)} шт."
    if shift.is_manually_edited:
        edited_local = utc_to_local(shift.edited_at) if shift.edited_at else None
        edited_text = f" ({edited_local:%m/%d/%Y %H:%M})" if edited_local else ""
        text += f"\n✏️ Изменена вручную{edited_text}"

    await callback.message.edit_text(
        text,
        reply_markup=shift_details_keyboard(shift_id, photos),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:photo:view:"))
async def admin_photo_view(callback: CallbackQuery) -> None:
    photo_id = int(callback.data.split(":")[3])

    async with async_session_maker() as session:
        photo_repo = ShiftPhotoRepository(session)
        photo = await photo_repo.get_by_id(photo_id)
        if photo is None:
            await callback.answer("Фото не найдено.", show_alert=True)
            return

    await callback.message.answer_photo(
        photo.tg_file_id,
        caption=f"Фото смены #{photo.shift_id}",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shifts:back:period:"))
async def admin_shifts_back_period(callback: CallbackQuery) -> None:
    user_id = int(callback.data.split(":")[4])
    await callback.message.edit_text(
        "Выберите период смен:",
        reply_markup=shift_period_keyboard(user_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:shifts:back:user:"))
async def admin_shifts_back_user(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    shift_id = int(parts[4])
    # Go back to shift list - we need user_id, get it from shift
    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shift = await shift_repo.get_by_id(shift_id)
        if shift:
            user_id = shift.user_id
            result = await session.execute(
                select(WorkShift).where(
                    WorkShift.user_id == user_id,
                    WorkShift.start_time >= datetime.now(timezone.utc) - timedelta(days=30),
                ).order_by(WorkShift.start_time.desc())
            )
            shifts = list(result.scalars().all())
            await callback.message.edit_text(
                "Смены:",
                reply_markup=shift_list_keyboard(shifts, user_id),
            )
    await callback.answer()


# --- Веб-панель ---

@router.message(F.text == "🌐 Веб-панель")
async def admin_web_panel(message: Message, current_user: User | None) -> None:
    if not _require_admin(current_user):
        await message.answer("Доступно только администраторам.")
        return
    await cmd_panel(message, current_user)
