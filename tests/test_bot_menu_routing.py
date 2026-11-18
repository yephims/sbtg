"""Регрессии меню бота: меню по роли и маршрутизация кнопок редактирования смены."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.bot.keyboards import role_menu_keyboard
from app.db.models import ShiftStatus, UserRole


def _texts(kb) -> list[str]:
    return [b.text for row in kb.keyboard for b in row]


def test_str_enum_returns_value() -> None:
    """str() роли и статуса — значение, а не 'UserRole.ADMIN' (Python 3.10)."""
    assert str(UserRole.ADMIN) == "admin"
    assert str(ShiftStatus.COMPLETED) == "completed"


@pytest.mark.parametrize(
    ("role", "expected", "absent"),
    [
        (UserRole.ADMIN, "🕒 Активные смены", "🟢 Начать смену"),
        (UserRole.MANAGER, "👥 Кто на объектах", "🟢 Начать смену"),
        (UserRole.WORKER, "🟢 Начать смену", "🕒 Активные смены"),
    ],
)
def test_role_menu_keyboard_by_role(role, expected, absent) -> None:
    texts = _texts(role_menu_keyboard(SimpleNamespace(role=role)))
    assert expected in texts
    assert absent not in texts


def _callback_handler_for(data: str) -> str | None:
    """Имя первого обработчика роутера shift, чей фильтр пропускает callback data."""
    from aiogram import F  # noqa: F401
    from aiogram.types import CallbackQuery, Chat, Message, User

    from app.bot.handlers import shift

    msg = Message(message_id=1, date=0, chat=Chat(id=1, type="private"))
    cb = CallbackQuery(
        id="1", from_user=User(id=1, is_bot=False, first_name="t"),
        chat_instance="1", data=data, message=msg,
    )
    for handler in shift.router.callback_query.handlers:
        if all(f.callback(cb) for f in handler.filters):
            return handler.callback.__name__
    return None


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ("shift:edit:7", "shift_edit_menu"),
        ("shift:edit:desc:7", "shift_edit_description_start"),
        ("shift:edit:start:7", "shift_edit_start_start"),
        ("shift:edit:end:7", "shift_edit_end_start"),
        ("shift:edit:photo:7", "shift_edit_photo_start"),
    ],
)
def test_shift_edit_buttons_route_to_own_handler(data, expected) -> None:
    assert _callback_handler_for(data) == expected
