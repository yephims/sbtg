"""Тесты middleware бота без реального Telegram API."""

from __future__ import annotations

from datetime import datetime, timezone  # noqa: UP017
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User

from app.bot.middlewares.auth import AuthMiddleware
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.db.models import User as DBUser


@pytest.mark.asyncio
async def test_db_session_middleware_adds_session_and_repo() -> None:
    """DbSessionMiddleware добавляет session и user_repo в data."""
    middleware = DbSessionMiddleware()
    event = Message(
        message_id=1,
        date=datetime.now(timezone.utc),  # noqa: UP017
        chat=Chat(id=1, type="private"),
        from_user=User(id=123, is_bot=False, first_name="Test"),
        text="/start",
    )
    data: dict = {}

    async def handler(event, data):
        assert "session" in data
        assert "user_repo" in data
        return "ok"

    result = await middleware(handler, event, data)
    assert result == "ok"


@pytest.mark.asyncio
async def test_auth_middleware_registered_user_active() -> None:
    """AuthMiddleware пропускает активного пользователя."""
    middleware = AuthMiddleware()
    event = Message(
        message_id=1,
        date=datetime.now(timezone.utc),  # noqa: UP017
        chat=Chat(id=1, type="private"),
        from_user=User(id=123, is_bot=False, first_name="Test"),
        text="/start",
    )
    data: dict = {"user_repo": MagicMock()}

    user = MagicMock(spec=DBUser)
    user.id = 1
    user.telegram_id = 123
    user.is_active = True
    data["user_repo"].get_by_telegram_id = AsyncMock(return_value=user)

    async def handler(event, data):
        assert data["current_user"] is user
        return "ok"

    result = await middleware(handler, event, data)
    assert result == "ok"


@pytest.mark.asyncio
async def test_auth_middleware_blocks_inactive_user() -> None:
    """AuthMiddleware блокирует неактивного пользователя (is_active=False)."""
    middleware = AuthMiddleware()
    event = MagicMock(spec=Message)
    event.from_user = User(id=123, is_bot=False, first_name="Test")
    event.answer = AsyncMock()
    data: dict = {"user_repo": MagicMock()}

    user = MagicMock(spec=DBUser)
    user.id = 1
    user.telegram_id = 123
    user.is_active = False
    data["user_repo"].get_by_telegram_id = AsyncMock(return_value=user)

    async def handler(event, data):
        return "should not reach"

    result = await middleware(handler, event, data)
    assert result is None
    event.answer.assert_awaited_once_with("Вы заблокированы. Обратитесь к администратору.")


@pytest.mark.asyncio
async def test_auth_middleware_unknown_user_passes() -> None:
    """AuthMiddleware пропускает не зарегистрированного пользователя (обработает /start)."""
    middleware = AuthMiddleware()
    event = Message(
        message_id=1,
        date=datetime.now(timezone.utc),  # noqa: UP017
        chat=Chat(id=1, type="private"),
        from_user=User(id=999, is_bot=False, first_name="Test"),
        text="/start",
    )
    data: dict = {"user_repo": MagicMock()}

    data["user_repo"].get_by_telegram_id = AsyncMock(return_value=None)

    async def handler(event, data):
        assert data["current_user"] is None
        return "ok"

    result = await middleware(handler, event, data)
    assert result == "ok"


@pytest.mark.asyncio
async def test_auth_middleware_callback_query_blocked() -> None:
    """AuthMiddleware блокирует неактивного пользователя в CallbackQuery."""
    middleware = AuthMiddleware()
    event = MagicMock(spec=CallbackQuery)
    event.from_user = User(id=123, is_bot=False, first_name="Test")
    event.answer = AsyncMock()
    data: dict = {"user_repo": MagicMock()}

    user = MagicMock(spec=DBUser)
    user.id = 1
    user.telegram_id = 123
    user.is_active = False
    data["user_repo"].get_by_telegram_id = AsyncMock(return_value=user)

    async def handler(event, data):
        return "should not reach"

    result = await middleware(handler, event, data)
    assert result is None
    event.answer.assert_awaited_once_with("Вы заблокированы.", show_alert=True)
