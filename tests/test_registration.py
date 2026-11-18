"""Тесты регистрации: ФИО, телефон, is_approved=False, уведомления менеджерам."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.types import Chat, Message, User

from app.bot.handlers.start import cmd_start


def _make_message_mock(from_user_id: int = 123, first_name: str = "Test") -> MagicMock:
    message = MagicMock(spec=Message)
    message.message_id = 1
    message.date = None
    message.chat = Chat(id=from_user_id, type="private")
    message.from_user = User(id=from_user_id, is_bot=False, first_name=first_name)
    message.text = "/start"
    message.answer = AsyncMock()
    return message


@pytest.mark.asyncio
async def test_start_registers_new_worker_is_approved_false() -> None:
    """Новый воркер регистрируется с is_approved=False."""
    from app.db.repositories.user_repository import UserRepository

    message = _make_message_mock()
    user_repo = MagicMock(spec=UserRepository)
    user_repo.get_by_telegram_id = AsyncMock(return_value=None)
    user_repo.create = AsyncMock(return_value=MagicMock())
    user_repo.session = MagicMock()
    user_repo.session.commit = AsyncMock()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = []

    with patch("app.bot.handlers.start.settings", mock_settings):
        await cmd_start(message, state=AsyncMock(), user_repo=user_repo, current_user=None)

    kwargs = user_repo.create.await_args.kwargs
    assert kwargs["telegram_id"] == 123
    assert kwargs["is_approved"] is False
    assert kwargs["is_active"] is True


@pytest.mark.asyncio
async def test_start_registers_admin_is_approved_true() -> None:
    """Админ из ADMIN_TELEGRAM_IDS регистрируется с is_approved=True и ролью admin."""
    from app.db.repositories.user_repository import UserRepository

    message = _make_message_mock(from_user_id=999)
    user_repo = MagicMock(spec=UserRepository)
    user_repo.get_by_telegram_id = AsyncMock(return_value=None)
    user_repo.create = AsyncMock(return_value=MagicMock())
    user_repo.session = MagicMock()
    user_repo.session.commit = AsyncMock()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = [999]

    with patch("app.bot.handlers.start.settings", mock_settings):
        await cmd_start(message, state=AsyncMock(), user_repo=user_repo, current_user=None)

    kwargs = user_repo.create.await_args.kwargs
    assert kwargs["role"] == "admin"
    assert kwargs["is_approved"] is True


@pytest.mark.asyncio
async def test_start_worker_gets_phone_request_keyboard() -> None:
    """Новому воркеру предлагается отправить телефон."""
    from app.db.repositories.user_repository import UserRepository

    message = _make_message_mock()
    user_repo = MagicMock(spec=UserRepository)
    user_repo.get_by_telegram_id = AsyncMock(return_value=None)
    user_repo.create = AsyncMock(return_value=MagicMock())
    user_repo.session = MagicMock()
    user_repo.session.commit = AsyncMock()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = []

    with patch("app.bot.handlers.start.settings", mock_settings):
        await cmd_start(message, state=AsyncMock(), user_repo=user_repo, current_user=None)

    # Проверяем, что отправлена клавиатура с запросом телефона
    call_args = message.answer.await_args
    assert call_args is not None
    assert "reply_markup" in call_args.kwargs


@pytest.mark.asyncio
async def test_process_phone_contact_saves_phone() -> None:
    """Обработчик контакта сохраняет телефон пользователю."""
    from app.bot.handlers.start import process_phone_contact

    message = _make_message_mock()
    message.contact = MagicMock()
    message.contact.phone_number = "+380501234567"

    current_user = MagicMock()
    current_user.id = 1
    current_user.phone = None
    current_user.telegram_id = 123

    # Мокаем сессию БД, чтобы не требовать live PostgreSQL
    fake_session = MagicMock()
    fake_session.commit = AsyncMock()
    fake_session.__aenter__ = AsyncMock(return_value=fake_session)
    fake_session.__aexit__ = AsyncMock(return_value=False)

    fake_user_repo = MagicMock()
    fake_user_repo.set_active = AsyncMock(return_value=None)
    fake_user_repo.get_by_id = AsyncMock(return_value=current_user)

    with patch("app.bot.handlers.start.async_session_maker") as mock_maker:
        mock_maker.return_value = fake_session
        with patch("app.bot.handlers.start.UserRepository", return_value=fake_user_repo):
            await process_phone_contact(message, current_user=current_user)

    assert current_user.phone == "+380501234567"
    fake_session.commit.assert_awaited_once()
    message.answer.assert_awaited_once()
    call_args = message.answer.await_args
    assert call_args.args[0] == "Спасибо! Номер телефона сохранён."


@pytest.mark.asyncio
async def test_registration_notifies_managers() -> None:
    """При регистрации воркера менеджеры получают уведомление."""
    from app.bot.handlers.start import _notify_managers_registration

    bot = MagicMock()
    bot.send_message = AsyncMock()

    mock_settings = MagicMock()
    mock_settings.admin_ids_list = [111, 222]

    with patch("app.bot.handlers.start.settings", mock_settings):
        await _notify_managers_registration(bot, user_id=5, full_name="Ivan", telegram_id=123)

    # Каждый админ получает уведомление
    assert bot.send_message.await_count == 2
    call_args_list = bot.send_message.await_args_list
    assert call_args_list[0].args[0] == 111
    assert call_args_list[1].args[0] == 222
    # Проверяем, что в тексте есть информация о сотруднике
    text_1 = call_args_list[0].args[1]
    assert "Ivan" in text_1
    assert "123" in text_1
