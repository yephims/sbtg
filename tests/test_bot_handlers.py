"""Тесты обработчиков бота без реального Telegram API."""

from __future__ import annotations

from datetime import datetime, timezone  # noqa: UP017
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.types import Chat, Message, User

from app.bot.handlers.start import cmd_start


class FakeSession:
    """Имитация async сессии."""

    def __init__(self):
        self.committed = False

    async def commit(self):
        self.committed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


def _make_message_mock(from_user_id: int = 123, first_name: str = "Test") -> MagicMock:
    """Создать мок Message с рабочим answer."""
    message = MagicMock(spec=Message)
    message.message_id = 1
    message.date = datetime.now(timezone.utc),  # noqa: UP017
    message.chat = Chat(id=from_user_id, type="private")
    message.from_user = User(id=from_user_id, is_bot=False, first_name=first_name)
    message.text = "/start"
    message.answer = AsyncMock()
    return message


@pytest.mark.asyncio
async def test_start_registers_new_worker() -> None:
    """/start регистрирует нового пользователя с ролью worker."""
    from app.db.repositories.user_repository import UserRepository

    message = _make_message_mock()
    user_repo = MagicMock(spec=UserRepository)
    user_repo.get_by_telegram_id = AsyncMock(return_value=None)
    user_repo.create = AsyncMock(return_value=MagicMock())
    user_repo.session = FakeSession()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = []

    with patch("app.bot.handlers.start.settings", mock_settings):
        await cmd_start(message, state=AsyncMock(), user_repo=user_repo, current_user=None)

    user_repo.create.assert_awaited_once()
    kwargs = user_repo.create.await_args.kwargs
    assert kwargs["telegram_id"] == 123
    assert kwargs["role"] == "worker"
    assert user_repo.session.committed is True


@pytest.mark.asyncio
async def test_start_registers_new_admin() -> None:
    """/start регистрирует пользователя из ADMIN_TELEGRAM_IDS с ролью admin."""
    from app.db.repositories.user_repository import UserRepository

    message = _make_message_mock(from_user_id=999)
    user_repo = MagicMock(spec=UserRepository)
    user_repo.get_by_telegram_id = AsyncMock(return_value=None)
    user_repo.create = AsyncMock(return_value=MagicMock())
    user_repo.session = FakeSession()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = [999]

    with patch("app.bot.handlers.start.settings", mock_settings):
        await cmd_start(message, state=AsyncMock(), user_repo=user_repo, current_user=None)

    kwargs = user_repo.create.await_args.kwargs
    assert kwargs["role"] == "admin"


@pytest.mark.asyncio
async def test_start_blocked_user() -> None:
    """/start для заблокированного пользователя."""
    message = _make_message_mock()
    blocked_user = MagicMock()
    blocked_user.is_active = False
    blocked_user.role = "worker"
    blocked_user.is_approved = True
    blocked_user.full_name = "Blocked User"

    await cmd_start(message, state=AsyncMock(), user_repo=MagicMock(), current_user=blocked_user)

    message.answer.assert_awaited_once_with(
        "Вы заблокированы. Обратитесь к администратору."
    )


@pytest.mark.asyncio
async def test_start_existing_active_user() -> None:
    """/start для существующего активного пользователя."""
    message = _make_message_mock()
    existing_user = MagicMock()
    existing_user.is_active = True
    existing_user.role = "worker"
    existing_user.is_approved = True
    existing_user.full_name = "Existing User"

    await cmd_start(message, state=AsyncMock(), user_repo=MagicMock(), current_user=existing_user)

    message.answer.assert_awaited_once()
