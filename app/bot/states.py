"""FSM состояния для бота."""

from aiogram.fsm.state import State, StatesGroup


class ShiftStates(StatesGroup):
    """Состояния для открытия и закрытия смены."""

    waiting_for_site = State()  # выбор объекта при открытии смены
    waiting_for_description = State()  # описание работ при закрытии
    waiting_for_photo_decision = State()  # спрашиваем, добавлять ли фото
    waiting_for_photo = State()  # фото при закрытии


class AdminStates(StatesGroup):
    """Состояния для админ-действий."""

    waiting_for_user_id = State()  # ввод ID пользователя для смены роли/блокировки
    waiting_for_new_role = State()  # ввод новой роли пользователя
    waiting_for_site_name = State()  # ввод названия объекта
    waiting_for_site_address = State()  # ввод адреса объекта
    waiting_for_site_value = State()  # ввод значения поля объекта
    waiting_for_hourly_rate = State()  # ввод ставки работника


class RegistrationStates(StatesGroup):
    """Состояния регистрации нового пользователя."""

    waiting_for_phone = State()  # ввод номера телефона
