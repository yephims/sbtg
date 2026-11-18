"""Обработчики смен: открытие, закрытие, отмена."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app.bot.keyboards import (
    cancel_keyboard,
    main_menu_keyboard,
    my_shifts_keyboard,
    photo_close_keyboard,
    photo_decision_keyboard,
    shift_card_keyboard,
    shift_edit_keyboard,
    sites_keyboard,
)
from app.bot.services.photo_saver import download_and_store_photo
from app.bot.states import ShiftStates
from app.core.config import settings
from app.core.timeutils import now_utc, utc_to_local
from app.db.models import Site, User, WorkShift
from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.session import async_session_maker
from app.services.shift_service import ShiftService as CoreShiftService

router = Router()


class ShiftService:
    """Легковесный сервис смен для обработчиков (не зависит от aiogram/FastAPI)."""

    def __init__(self, session):
        self.session = session
        self.shift_repo = ShiftRepository(session)
        self.site_repo = SiteRepository(session)

    async def get_active_shift(self, user_id: int):
        return await self.shift_repo.get_active_by_user(user_id)

    async def get_sites(self) -> list[Site]:
        result = await self.session.execute(select(Site).where(Site.is_active == True))  # noqa: E712
        return list(result.scalars().all())

    async def open_shift(self, user_id: int, site_id: int):
        user_result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        user = user_result.scalar_one_or_none()
        if user is None:
            raise ValueError("User not found")
        if not user.is_active:
            raise ValueError("User is not active")

        active = await self.shift_repo.get_active_by_user(user_id)
        if active is not None:
            raise ValueError("Already has active shift")

        shift = await self.shift_repo.create(
            user_id=user_id,
            site_id=site_id,
            start_time=now_utc(),
            status="active",
        )
        await self.session.commit()
        return shift

    async def close_shift(self, shift_id: int, description: str | None = None):
        shift = await self.shift_repo.get_by_id(shift_id)
        if shift is None:
            raise ValueError("Shift not found")
        if shift.closed_at is not None:
            raise ValueError("Shift already closed")

        end_time = now_utc()
        await self.shift_repo.close(
            shift,
            end_time=end_time,
            closed_at=end_time,
            close_reason=None,
            status="completed",
        )
        if description is not None:
            shift.description = description
        await self.session.commit()
        return shift


@router.message(Command("shift"))
@router.message(F.text == "🟢 Начать смену")
async def open_shift_cmd(message: Message, current_user: User | None) -> None:
    """Открытие смены: выбор объекта."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return
    if not current_user.is_active:
        await message.answer("Вы заблокированы.")
        return

    async with async_session_maker() as session:
        service = ShiftService(session)
        active = await service.get_active_shift(current_user.id)
        if active is not None:
            await message.answer(
                "У вас уже есть активная смена.",
                reply_markup=main_menu_keyboard(has_active_shift=True),
            )
            return

        sites = await service.get_sites()
        if not sites:
            await message.answer("Нет доступных объектов. Обратитесь к менеджеру.")
            return

        await message.answer(
            "Выберите объект для начала смены:",
            reply_markup=sites_keyboard(sites),
        )


@router.callback_query(F.data.startswith("shift:site:"))
async def shift_site_selected(callback: CallbackQuery, state: FSMContext) -> None:
    """Пользователь выбрал объект — открываем смену."""
    site_id = int(callback.data.split(":")[2])
    telegram_id = callback.from_user.id

    async with async_session_maker() as session:
        from sqlalchemy import select

        from app.db.models import User

        user_result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_result.scalar_one_or_none()
        if user is None or not user.is_active:
            await callback.answer("Пользователь не найден или заблокирован.")
            return

        service = ShiftService(session)
        try:
            shift = await service.open_shift(user_id=user.id, site_id=site_id)
            await callback.message.edit_text(
                f"✅ Смена начата на объекте.\n"
                f"Время начала: {shift.start_time:%d.%m.%Y %H:%M}"
            )
            await state.clear()
        except ValueError as e:
            await callback.answer(str(e), show_alert=True)
    await callback.answer()


@router.message(Command("close"))
@router.message(F.text == "🔴 Завершить смену")
async def close_shift_cmd(message: Message, state: FSMContext, current_user: User | None) -> None:
    """Начало закрытия смены: ввод описания."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    current_state = await state.get_state()
    if current_state in (ShiftStates.waiting_for_description, ShiftStates.waiting_for_photo_decision, ShiftStates.waiting_for_photo):
        await message.answer("Вы уже в процессе завершения смены. Продолжите ввод.")
        return

    async with async_session_maker() as session:
        service = ShiftService(session)
        active = await service.get_active_shift(current_user.id)
        if active is None:
            await message.answer("У вас нет активной смены.")
            return

        await state.update_data(shift_id=active.id)
        await state.set_state(ShiftStates.waiting_for_description)
        await message.answer(
            "Опишите выполненные работы:",
            reply_markup=cancel_keyboard(),
        )


@router.message(ShiftStates.waiting_for_description)
async def shift_description(message: Message, state: FSMContext) -> None:
    """Получение описания работ."""
    await state.update_data(description=message.text)
    await state.set_state(ShiftStates.waiting_for_photo_decision)
    await message.answer(
        "Добавить фото к отчёту?",
        reply_markup=photo_decision_keyboard(),
    )


@router.callback_query(F.data == "shift:photo:yes")
async def shift_photo_yes(callback: CallbackQuery, state: FSMContext) -> None:
    """Пользователь хочет добавить фото."""
    await state.set_state(ShiftStates.waiting_for_photo)
    await callback.message.edit_text(
        "Пришлите фото отчёта (можно несколько, затем нажмите 'Завершить смену'):",
        reply_markup=photo_close_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "shift:photo:no")
async def shift_photo_no(callback: CallbackQuery, state: FSMContext) -> None:
    """Пользователь не хочет добавлять фото — переходим к подтверждению закрытия."""
    data = await state.get_data()
    shift_id = data.get("shift_id")

    async with async_session_maker() as session:
        service = ShiftService(session)
        try:
            shift = await service.close_shift(shift_id=shift_id, description=data.get("description"))
        except ValueError as e:
            await callback.answer(str(e), show_alert=True)
            return

    await state.clear()
    await callback.message.edit_text(
        f"✅ Смена завершена.\n"
        f"Время окончания: {shift.end_time:%d.%m.%Y %H:%M}\n"
        f"Описание: {data.get('description') or '—'}\n"
        f"Фото: 0 шт."
    )
    await callback.answer()


@router.message(ShiftStates.waiting_for_photo, F.photo)
async def shift_photo(message: Message, state: FSMContext) -> None:
    """Получение фото (включая несколько из галереи через media_group)."""
    data = await state.get_data()
    photos = data.get("photos", [])
    media_group_id = message.media_group_id

    if media_group_id:
        # Собираем фото из медиагруппы
        pending_groups = data.get("pending_media_groups", {})
        group_photos = pending_groups.get(media_group_id, [])
        group_photos.append(message.photo[-1].file_id)
        pending_groups[media_group_id] = group_photos
        await state.update_data(pending_media_groups=pending_groups)
        # Не отвечаем на каждое фото из группы — подождём завершения группы
        return

    photos.append(message.photo[-1].file_id)
    await state.update_data(photos=photos)
    await message.answer(
        f"Фото добавлено ({len(photos)}). Пришлите ещё или нажмите 'Завершить смену':",
        reply_markup=photo_close_keyboard(),
    )


@router.message(ShiftStates.waiting_for_photo)
async def shift_photo_no_photo(message: Message, state: FSMContext) -> None:
    """Не-фото сообщение в состоянии ожидания фото — предлагаем завершить."""
    await message.answer(
        "Пришлите фото или нажмите 'Завершить смену':",
        reply_markup=photo_close_keyboard(),
    )


@router.callback_query(F.data == "shift:confirm_close")
async def confirm_close(callback: CallbackQuery, state: FSMContext) -> None:
    """Завершение смены с описанием и фото."""
    data = await state.get_data()
    shift_id = data.get("shift_id")
    description = data.get("description")
    photos = data.get("photos", [])

    # Добавляем фото из необработанных медиагрупп (галерея)
    pending_groups = data.get("pending_media_groups", {})
    for group_photos in pending_groups.values():
        photos.extend(group_photos)

    # Ограничение 10 фото
    if len(photos) > 10:
        photos = photos[:10]

    async with async_session_maker() as session:
        service = ShiftService(session)
        try:
            shift = await service.close_shift(shift_id=shift_id, description=description)
        except ValueError as e:
            await callback.answer(str(e), show_alert=True)
            return

        # Сохраняем фото в БД и на диск
        photo_repo = ShiftPhotoRepository(session)
        for file_id in photos:
            local_path = await download_and_store_photo(
                bot=callback.bot,
                file_id=file_id,
                site_id=shift.site_id,
            )
            await photo_repo.create(
                shift_id=shift.id,
                tg_file_id=file_id,
                local_path=local_path,
            )
        await session.commit()

        await callback.message.edit_text(
            f"✅ Смена завершена.\n"
            f"Время окончания: {shift.end_time:%d.%m.%Y %H:%M}\n"
            f"Описание: {description or '—'}\n"
            f"Фото: {len(photos)} шт."
        )

    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "shift:cancel")
async def shift_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    """Отмена любого шага FSM с возвратом в главное меню."""
    await state.clear()
    await callback.message.edit_text("Действие отменено.")
    await callback.message.answer("Главное меню:", reply_markup=main_menu_keyboard())
    await callback.answer()


@router.message(F.text == "📸 Добавить фото")
async def add_photo_to_active_shift(message: Message, state: FSMContext, current_user: User | None) -> None:
    """Добавить фото к активной смене."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    async with async_session_maker() as session:
        service = ShiftService(session)
        active = await service.get_active_shift(current_user.id)
        if active is None:
            await message.answer("У вас нет активной смены.")
            return

        await state.update_data(shift_id=active.id, photos=[])
        await state.set_state(ShiftStates.waiting_for_photo)
        await message.answer(
            "Пришлите фото (до 10 шт.), затем нажмите 'Завершить смену':",
            reply_markup=photo_close_keyboard(),
        )


@router.message(F.text == "📋 Моя смена")
async def my_current_shift(message: Message, current_user: User | None) -> None:
    """Показать текущую активную смену пользователя."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    async with async_session_maker() as session:
        service = ShiftService(session)
        active = await service.get_active_shift(current_user.id)
        if active is None:
            await message.answer("У вас нет активной смены.")
            return

        site_result = await session.execute(
            select(Site).where(Site.id == active.site_id)
        )
        site = site_result.scalar_one_or_none()

        start_local = utc_to_local(active.start_time)
        await message.answer(
            f"📋 Ваша активная смена\n"
            f"Объект: {site.name if site else '—'}\n"
            f"Начало: {start_local:%d.%m.%Y %H:%M}\n"
            f"Статус: активна"
        )


@router.message(F.text == "📅 Мои смены за неделю")
async def my_shifts_week(message: Message, current_user: User | None) -> None:
    """Показать смены пользователя за последние 7 дней списком с переходом в карточку."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    async with async_session_maker() as session:
        now = now_utc()
        week_ago = now - timedelta(days=7)

        result = await session.execute(
            select(WorkShift)
            .where(
                WorkShift.user_id == current_user.id,
                WorkShift.start_time >= week_ago,
            )
            .order_by(WorkShift.start_time.desc())
        )
        shifts = list(result.scalars().all())

    if not shifts:
        await message.answer("Нет смен за последние 7 дней.")
        return

    await message.answer(
        "📅 Ваши смены за неделю (нажмите на смену, чтобы открыть):",
        reply_markup=my_shifts_keyboard(shifts),
    )


async def _shift_card_text(session, shift: WorkShift) -> str:
    """Текст карточки смены."""
    site_result = await session.execute(select(Site).where(Site.id == shift.site_id))
    site = site_result.scalar_one_or_none()
    photo_repo = ShiftPhotoRepository(session)
    photos = await photo_repo.get_by_shift(shift.id)

    start_local = utc_to_local(shift.start_time)
    if shift.end_time:
        end_local = utc_to_local(shift.end_time)
        hours = (shift.end_time - shift.start_time).total_seconds() / 3600
        end_text = f"{end_local:%m/%d/%Y %H:%M}"
        hours_text = f"{hours:.2f} ч"
    else:
        end_text = "—"
        hours_text = "—"

    status_text = {
        "active": "активна",
        "completed": "завершена",
        "auto_closed": "автозакрыта",
    }.get(str(shift.status), str(shift.status))

    lines = [
        f"🕒 Смена #{shift.id}",
        f"Объект: {site.name if site else '—'}",
        f"Начало: {start_local:%m/%d/%Y %H:%M}",
        f"Окончание: {end_text}",
        f"Отработано: {hours_text}",
        f"Статус: {status_text}",
        f"Описание: {shift.description or '—'}",
        f"Фото: {len(photos)}",
    ]
    if shift.is_manually_edited:
        edited_local = utc_to_local(shift.edited_at) if shift.edited_at else None
        edited_text = f" ({edited_local:%m/%d/%Y %H:%M})" if edited_local else ""
        lines.append(f"✏️ Изменена вручную{edited_text}")
    return "\n".join(lines)


@router.callback_query(F.data == "shift:list")
async def shift_list_back(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    """Вернуться к списку смен за неделю."""
    await state.clear()
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return

    async with async_session_maker() as session:
        week_ago = now_utc() - timedelta(days=7)
        result = await session.execute(
            select(WorkShift)
            .where(
                WorkShift.user_id == current_user.id,
                WorkShift.start_time >= week_ago,
            )
            .order_by(WorkShift.start_time.desc())
        )
        shifts = list(result.scalars().all())

    if not shifts:
        await callback.message.edit_text("Нет смен за последние 7 дней.")
        await callback.answer()
        return

    await callback.message.edit_text(
        "📅 Ваши смены за неделю (нажмите на смену, чтобы открыть):",
        reply_markup=my_shifts_keyboard(shifts),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shift:view:"))
async def shift_card(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    """Карточка смены: объект, время, описание, фото."""
    await state.clear()
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return

    shift_id = int(callback.data.split(":")[2])
    async with async_session_maker() as session:
        shift = await session.get(WorkShift, shift_id)
        if shift is None or shift.user_id != current_user.id:
            await callback.answer("Смена не найдена.", show_alert=True)
            return
        text = await _shift_card_text(session, shift)
        is_closed = shift.closed_at is not None

    await callback.message.edit_text(
        text,
        reply_markup=shift_card_keyboard(shift_id, is_closed),
    )
    await callback.answer()


@router.callback_query(F.data.regexp(r"^shift:edit:\d+$"))
async def shift_edit_menu(callback: CallbackQuery, state: FSMContext, current_user: User | None) -> None:
    """Меню редактирования смены."""
    await state.clear()
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return

    parts = callback.data.split(":")
    shift_id = int(parts[-1])

    async with async_session_maker() as session:
        shift = await session.get(WorkShift, shift_id)
        if shift is None or shift.user_id != current_user.id:
            await callback.answer("Смена не найдена.", show_alert=True)
            return
        if shift.closed_at is None:
            await callback.answer("Активную смену редактировать нельзя.", show_alert=True)
            return

    await callback.message.edit_text(
        "✏️ Редактирование смены\nВыберите, что изменить:",
        reply_markup=shift_edit_keyboard(shift_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shift:edit:desc:"))
async def shift_edit_description_start(
    callback: CallbackQuery, state: FSMContext, current_user: User | None
) -> None:
    """Запрос нового описания смены."""
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return
    shift_id = int(callback.data.split(":")[3])
    await state.update_data(edit_shift_id=shift_id)
    await state.set_state(ShiftStates.waiting_for_edit_description)
    await callback.message.edit_text(
        "Введите новое описание смены:",
        reply_markup=shift_edit_keyboard(shift_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shift:edit:start:"))
async def shift_edit_start_start(
    callback: CallbackQuery, state: FSMContext, current_user: User | None
) -> None:
    """Запрос нового времени начала смены."""
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return
    shift_id = int(callback.data.split(":")[3])
    await state.update_data(edit_shift_id=shift_id)
    await state.set_state(ShiftStates.waiting_for_edit_start)
    await callback.message.edit_text(
        "Введите новое время начала в формате ММ/ДД/ГГГГ ЧЧ:ММ\n"
        "Например: 11/18/2026 08:00",
        reply_markup=shift_edit_keyboard(shift_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shift:edit:end:"))
async def shift_edit_end_start(
    callback: CallbackQuery, state: FSMContext, current_user: User | None
) -> None:
    """Запрос нового времени окончания смены."""
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return
    shift_id = int(callback.data.split(":")[3])
    await state.update_data(edit_shift_id=shift_id)
    await state.set_state(ShiftStates.waiting_for_edit_end)
    await callback.message.edit_text(
        "Введите новое время окончания в формате ММ/ДД/ГГГГ ЧЧ:ММ\n"
        "Например: 11/18/2026 17:30",
        reply_markup=shift_edit_keyboard(shift_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shift:edit:photo:"))
async def shift_edit_photo_start(
    callback: CallbackQuery, state: FSMContext, current_user: User | None
) -> None:
    """Запрос фото для добавления к смене."""
    if current_user is None:
        await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
        return
    shift_id = int(callback.data.split(":")[3])
    await state.update_data(edit_shift_id=shift_id)
    await state.set_state(ShiftStates.waiting_for_edit_photo)
    await callback.message.edit_text(
        "Пришлите фото, которое нужно добавить к смене:",
        reply_markup=shift_edit_keyboard(shift_id),
    )
    await callback.answer()


def _parse_local_datetime(value: str) -> datetime:
    """Разобрать 'ММ/ДД/ГГГГ ЧЧ:ММ' в timezone-aware UTC."""
    parsed = datetime.strptime(value.strip(), "%m/%d/%Y %H:%M").replace(tzinfo=ZoneInfo(settings.TIMEZONE))
    return parsed.astimezone(timezone.utc)


_EDIT_ERRORS_RU = {
    "End time must be after start time": "окончание должно быть позже начала.",
    "longer than": "смена не может быть длиннее 24 часов.",
    "in the future": "время не может быть в будущем.",
    "still active": "активную смену редактировать нельзя.",
    "another user": "это не ваша смена.",
    "photos": "у смены уже 10 фото.",
}


def _edit_error_text(error: ValueError) -> str:
    """Русский текст ошибки правки смены (сервис общий с веб-панелью и пишет по-английски)."""
    message = str(error)
    for key, text in _EDIT_ERRORS_RU.items():
        if key in message:
            return text
    return message


async def _apply_shift_edit(
    message: Message,
    state: FSMContext,
    current_user: User | None,
    **kwargs,
) -> None:
    """Применить правку смены и показать обновлённую карточку."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    data = await state.get_data()
    shift_id = data.get("edit_shift_id")
    if shift_id is None:
        await state.clear()
        await message.answer("Смена не выбрана. Откройте «Мои смены за неделю».")
        return

    async with async_session_maker() as session:
        service = CoreShiftService(session)
        try:
            await service.update_shift(shift_id=shift_id, user_id=current_user.id, **kwargs)
        except ValueError as e:
            await message.answer(f"Не удалось сохранить: {_edit_error_text(e)}")
            return

        shift = await session.get(WorkShift, shift_id)
        text = await _shift_card_text(session, shift)

    await state.clear()
    await message.answer(text, reply_markup=shift_card_keyboard(shift_id, True))


@router.message(ShiftStates.waiting_for_edit_description)
async def shift_edit_description_save(
    message: Message, state: FSMContext, current_user: User | None
) -> None:
    """Сохранить новое описание смены."""
    description = (message.text or "").strip()
    if not description:
        await message.answer("Описание не может быть пустым. Введите текст:")
        return
    await _apply_shift_edit(message, state, current_user, description=description)


@router.message(ShiftStates.waiting_for_edit_start)
async def shift_edit_start_save(
    message: Message, state: FSMContext, current_user: User | None
) -> None:
    """Сохранить новое время начала смены."""
    try:
        start_time = _parse_local_datetime(message.text or "")
    except ValueError:
        await message.answer("Неверный формат. Введите как 11/18/2026 08:00")
        return
    await _apply_shift_edit(message, state, current_user, start_time=start_time)


@router.message(ShiftStates.waiting_for_edit_end)
async def shift_edit_end_save(
    message: Message, state: FSMContext, current_user: User | None
) -> None:
    """Сохранить новое время окончания смены."""
    try:
        end_time = _parse_local_datetime(message.text or "")
    except ValueError:
        await message.answer("Неверный формат. Введите как 11/18/2026 17:30")
        return
    await _apply_shift_edit(message, state, current_user, end_time=end_time)


@router.message(ShiftStates.waiting_for_edit_photo, F.photo)
async def shift_edit_photo_save(
    message: Message, state: FSMContext, current_user: User | None
) -> None:
    """Скачать фото и добавить его к смене."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    data = await state.get_data()
    shift_id = data.get("edit_shift_id")
    if shift_id is None:
        await state.clear()
        await message.answer("Смена не выбрана. Откройте «Мои смены за неделю».")
        return

    file_id = message.photo[-1].file_id

    async with async_session_maker() as session:
        shift = await session.get(WorkShift, shift_id)
        if shift is None or shift.user_id != current_user.id:
            await state.clear()
            await message.answer("Смена не найдена.")
            return
        site_id = shift.site_id

        try:
            local_path = await download_and_store_photo(
                bot=message.bot,
                file_id=file_id,
                site_id=site_id,
            )
            service = CoreShiftService(session)
            await service.add_photo_to_shift(
                shift_id=shift_id,
                user_id=current_user.id,
                tg_file_id=file_id,
                local_path=local_path,
            )
        except ValueError as e:
            await message.answer(f"Не удалось добавить фото: {_edit_error_text(e)}")
            return

        shift = await session.get(WorkShift, shift_id)
        text = await _shift_card_text(session, shift)

    await state.clear()
    await message.answer(text, reply_markup=shift_card_keyboard(shift_id, True))


@router.message(ShiftStates.waiting_for_edit_photo)
async def shift_edit_photo_no_photo(message: Message, state: FSMContext) -> None:
    """Не-фото сообщение в состоянии добавления фото."""
    data = await state.get_data()
    shift_id = data.get("edit_shift_id")
    await message.answer(
        "Пришлите фото или вернитесь назад:",
        reply_markup=shift_edit_keyboard(shift_id) if shift_id else None,
    )
