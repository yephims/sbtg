"""Клавиатуры для бота."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from app.db.models import Site, User

HOME_BUTTON = "🏠 Главное меню"
BACK_BUTTON = "🔙 Назад"


def main_menu_keyboard(has_active_shift: bool = False) -> ReplyKeyboardMarkup:
    """Главное меню сотрудника — всегда обе кнопки."""
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="🟢 Начать смену"), KeyboardButton(text="🔴 Завершить смену"))
    builder.row(KeyboardButton(text="📸 Добавить фото"))
    builder.row(KeyboardButton(text="📋 Моя смена"))
    builder.row(KeyboardButton(text="📅 Мои смены за неделю"))
    return builder.as_markup(resize_keyboard=True)


def role_menu_keyboard(user: User) -> ReplyKeyboardMarkup:
    """Главное меню по роли: админ и менеджер не получают меню сотрудника со сменами."""
    role = str(user.role)
    if role == "admin":
        return admin_menu_keyboard()
    if role == "manager":
        return manager_menu_keyboard()
    return main_menu_keyboard()


def back_keyboard() -> ReplyKeyboardMarkup:
    """Кнопка назад на любом уровне меню."""
    builder = ReplyKeyboardBuilder()
    builder.button(text=BACK_BUTTON)
    return builder.as_markup(resize_keyboard=True)


def sites_keyboard(sites: list[Site]) -> InlineKeyboardMarkup:
    """Клавиатура выбора объекта при открытии смены."""
    builder = InlineKeyboardBuilder()
    for site in sites:
        builder.button(text=site.name, callback_data=f"shift:site:{site.id}")
    builder.button(text="❌ Отмена", callback_data="shift:cancel")
    builder.adjust(1)
    return builder.as_markup()


def cancel_keyboard() -> InlineKeyboardMarkup:
    """Кнопка отмены на любом шаге FSM."""
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="shift:cancel")
    return builder.as_markup()


def confirm_close_keyboard() -> InlineKeyboardMarkup:
    """Подтверждение закрытия смены."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Завершить", callback_data="shift:confirm_close")
    builder.button(text="❌ Отмена", callback_data="shift:cancel")
    return builder.as_markup()


def photo_decision_keyboard() -> InlineKeyboardMarkup:
    """Спросить, добавлять ли фото к закрытию смены."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да", callback_data="shift:photo:yes")
    builder.button(text="❌ Нет", callback_data="shift:photo:no")
    builder.adjust(2)
    return builder.as_markup()


def photo_close_keyboard() -> InlineKeyboardMarkup:
    """Кнопки после добавления фото: завершить или отменить."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Завершить смену", callback_data="shift:confirm_close")
    builder.button(text="❌ Отмена", callback_data="shift:cancel")
    return builder.as_markup()


def manager_menu_keyboard() -> ReplyKeyboardMarkup:
    """Меню менеджера."""
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="👥 Кто на объектах"))
    builder.row(KeyboardButton(text="🏗️ Объекты"))
    builder.row(KeyboardButton(text="📊 Отчёт"))
    builder.row(KeyboardButton(text="📸 Фото"))
    builder.row(KeyboardButton(text="👷 Работники"))
    builder.row(KeyboardButton(text="🌐 Веб-панель"))
    builder.row(KeyboardButton(text=HOME_BUTTON))
    return builder.as_markup(resize_keyboard=True)


def admin_menu_keyboard() -> ReplyKeyboardMarkup:
    """Меню администратора."""
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="🕒 Активные смены"))
    builder.row(KeyboardButton(text="🕒 Смены"))
    builder.row(KeyboardButton(text="👥 Пользователи"))
    builder.row(KeyboardButton(text="🔧 Управление объектами"))
    builder.row(KeyboardButton(text="🌐 Веб-панель"))
    builder.row(KeyboardButton(text=HOME_BUTTON))
    return builder.as_markup(resize_keyboard=True)


def user_roles_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура выбора категории пользователей."""
    builder = InlineKeyboardBuilder()
    builder.button(text="👷 Сотрудники", callback_data="admin:users:role:worker")
    builder.button(text="👮 Менеджеры", callback_data="admin:users:role:manager")
    builder.button(text="🔧 Админы", callback_data="admin:users:role:admin")
    builder.button(text="📨 Запросы", callback_data="admin:users:requests")
    builder.button(text="🔙 Назад", callback_data="admin:users:back:roles")
    builder.adjust(1)
    return builder.as_markup()


def users_list_keyboard(users: list[User], back_callback: str) -> InlineKeyboardMarkup:
    """Клавиатура со списком пользователей."""
    builder = InlineKeyboardBuilder()
    for user in users:
        status = "✅" if user.is_active else "❌"
        approved = "✅" if user.is_approved else "⏳"
        builder.button(
            text=f"{status}{approved} {user.full_name} (ID: {user.telegram_id})",
            callback_data=f"admin:users:view:{user.id}",
        )
    builder.button(text="🔙 Назад", callback_data=back_callback)
    builder.adjust(1)
    return builder.as_markup()


def user_action_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура действий с пользователем."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Сменить роль", callback_data=f"admin:role:{user_id}")
    builder.button(text="💰 Ставка", callback_data=f"admin:rate:{user_id}")
    builder.button(text="🚫 Заблокировать", callback_data=f"admin:block:{user_id}")
    builder.button(text="🕒 Смены", callback_data=f"admin:shifts:user:{user_id}")
    builder.button(text="🔙 Назад", callback_data="admin:users:back:view")
    builder.adjust(1)
    return builder.as_markup()


def role_selection_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура выбора роли пользователя."""
    builder = InlineKeyboardBuilder()
    builder.button(text="👷 Сотрудник", callback_data=f"admin:set_role:worker:{user_id}")
    builder.button(text="👮 Менеджер", callback_data=f"admin:set_role:manager:{user_id}")
    builder.button(text="🔧 Админ", callback_data=f"admin:set_role:admin:{user_id}")
    builder.button(text="❌ Отмена", callback_data="admin:cancel")
    builder.adjust(1)
    return builder.as_markup()


def site_management_keyboard(sites: list[Site]) -> InlineKeyboardMarkup:
    """Клавиатура управления объектами."""
    builder = InlineKeyboardBuilder()
    for site in sites:
        status = "✅" if site.is_active else "❌"
        builder.button(
            text=f"{status} {site.name}",
            callback_data=f"admin:site_edit:{site.id}",
        )
    builder.button(text="+ Добавить объект", callback_data="admin:site_add")
    builder.button(text="🔙 Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def site_action_keyboard(site_id: int, is_active: bool) -> InlineKeyboardMarkup:
    """Клавиатура действий с объектом."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Изменить название", callback_data=f"admin:site_edit_name:{site_id}")
    builder.button(text="✏️ Изменить адрес", callback_data=f"admin:site_edit_address:{site_id}")
    if is_active:
        builder.button(text="🗑️ Архивировать", callback_data=f"admin:site_toggle:{site_id}")
    else:
        builder.button(text="✅ Активировать", callback_data=f"admin:site_toggle:{site_id}")
    builder.button(text="🔙 Назад", callback_data="admin:site_back")
    builder.adjust(1)
    return builder.as_markup()




def shift_list_keyboard(shifts: list, user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура списка смен пользователя."""
    builder = InlineKeyboardBuilder()
    for s in shifts:
        start_local = s.start_time.strftime("%d.%m %H:%M") if s.start_time else "?"
        builder.button(
            text=f"• {start_local}",
            callback_data=f"admin:shift:view:{s.id}",
        )
    builder.button(text="🔙 Назад", callback_data=f"admin:shifts:back:period:{user_id}")
    builder.adjust(1)
    return builder.as_markup()


def shift_period_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура выбора периода смен."""
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Сегодня", callback_data=f"admin:shift_period:today:{user_id}")
    builder.button(text="📅 Эта неделя", callback_data=f"admin:shift_period:week:{user_id}")
    builder.button(text="📅 Прошлая неделя", callback_data=f"admin:shift_period:last_week:{user_id}")
    builder.button(text="🔙 Назад", callback_data=f"admin:users:back:view:{user_id}")
    builder.adjust(1)
    return builder.as_markup()


def admin_shift_site_keyboard(sites: list[Site]) -> InlineKeyboardMarkup:
    """Клавиатура выбора объекта для админ-просмотра смен."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🏗️ Все объекты", callback_data="admin:shifts:site:all")
    for site in sites:
        builder.button(
            text=site.name,
            callback_data=f"admin:shifts:site:{site.id}",
        )
    builder.button(text="🔙 Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def admin_shift_period_keyboard(site_id: int | str) -> InlineKeyboardMarkup:
    """Клавиатура выбора периода смен для админа."""
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Сегодня", callback_data=f"admin:shifts:period:today:{site_id}")
    builder.button(text="📅 Эта неделя", callback_data=f"admin:shifts:period:week:{site_id}")
    builder.button(text="📅 Прошлая неделя", callback_data=f"admin:shifts:period:last_week:{site_id}")
    builder.button(text="🔙 Назад", callback_data="admin:shifts:back:sites")
    builder.adjust(1)
    return builder.as_markup()


def admin_shift_list_keyboard(shifts: list, site_id: int | str) -> InlineKeyboardMarkup:
    """Клавиатура списка смен для админа."""
    builder = InlineKeyboardBuilder()
    for s in shifts:
        start_local = s.start_time.strftime("%d.%m %H:%M") if s.start_time else "?"
        mark = " ✏️" if getattr(s, "is_manually_edited", False) else ""
        builder.button(
            text=f"• {start_local} #{s.id}{mark}",
            callback_data=f"admin:shift:view:{s.id}",
        )
    builder.button(text="🔙 Назад", callback_data=f"admin:shifts:back:period:{site_id}")
    builder.adjust(1)
    return builder.as_markup()


def my_shifts_keyboard(shifts: list) -> InlineKeyboardMarkup:
    """Список смен сотрудника за неделю — каждая смена открывается по клику."""
    from app.core.timeutils import utc_to_local

    builder = InlineKeyboardBuilder()
    for s in shifts:
        start_local = utc_to_local(s.start_time) if s.start_time else None
        start_text = start_local.strftime("%m/%d %H:%M") if start_local else "?"
        mark = " ✏️" if getattr(s, "is_manually_edited", False) else ""
        builder.button(
            text=f"• {start_text}{mark}",
            callback_data=f"shift:view:{s.id}",
        )
    builder.adjust(1)
    return builder.as_markup()


def shift_card_keyboard(shift_id: int, is_closed: bool) -> InlineKeyboardMarkup:
    """Карточка смены: редактировать (только закрытая) и назад."""
    builder = InlineKeyboardBuilder()
    if is_closed:
        builder.button(text="✏️ Редактировать", callback_data=f"shift:edit:{shift_id}")
    builder.button(text="🔙 Назад", callback_data="shift:list")
    builder.adjust(1)
    return builder.as_markup()


def shift_edit_keyboard(shift_id: int) -> InlineKeyboardMarkup:
    """Меню редактирования смены."""
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Описание", callback_data=f"shift:edit:desc:{shift_id}")
    builder.button(text="🕒 Время начала", callback_data=f"shift:edit:start:{shift_id}")
    builder.button(text="🕒 Время окончания", callback_data=f"shift:edit:end:{shift_id}")
    builder.button(text="📸 Добавить фото", callback_data=f"shift:edit:photo:{shift_id}")
    builder.button(text="🔙 Назад", callback_data=f"shift:view:{shift_id}")
    builder.adjust(1)
    return builder.as_markup()


def shift_details_keyboard(shift_id: int, photos: list) -> InlineKeyboardMarkup:
    """Клавиатура деталей смены с фото."""
    builder = InlineKeyboardBuilder()
    for photo in photos:
        builder.button(
            text=f"📸 Фото #{photo.id}",
            callback_data=f"admin:photo:view:{photo.id}",
        )
    builder.button(text="🔙 Назад", callback_data=f"admin:shifts:back:user:{shift_id}")
    builder.adjust(1)
    return builder.as_markup()


def _registration_keyboard(user_id: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить", callback_data=f"reg:confirm:{user_id}")
    builder.button(text="❌ Отклонить", callback_data=f"reg:reject:{user_id}")
    builder.adjust(2)
    return builder.as_markup()


def _phone_request_keyboard():
    from aiogram.utils.keyboard import ReplyKeyboardBuilder

    builder = ReplyKeyboardBuilder()
    builder.button(text="📱 Отправить телефон", request_contact=True)
    builder.button(text="❌ Пропустить")
    builder.adjust(1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)
