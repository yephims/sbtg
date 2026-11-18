"""Обработчик команды /panel: magic-ссылка для входа в веб-панель."""

from __future__ import annotations

import os

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.core.security import generate_token, hash_token, make_expires_at
from app.db.models import User
from app.db.repositories.magic_token_repository import MagicTokenRepository
from app.db.session import async_session_maker

router = Router()


@router.message(Command("panel"))
@router.message(F.text == "/panel")
async def cmd_panel(message: Message, current_user: User | None) -> None:
    """Команда /panel: выдаёт magic-ссылку менеджеру или администратору."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return
    if current_user.role not in ("manager", "admin"):
        await message.answer("Команда /panel доступна только менеджерам и администраторам.")
        return

    domain = os.environ.get("WEB_BASE_URL", "http://localhost:8000").rstrip("/")

    async with async_session_maker() as session:
        token_repo = MagicTokenRepository(session)
        token = generate_token()
        token_hash = hash_token(token)
        expires_at = make_expires_at()

        await token_repo.create(
            token_hash=token_hash,
            user_id=current_user.id,
            expires_at=expires_at,
        )
        await session.commit()

        link = f"{domain}/auth/magic?token={token}"
        await message.answer(
            f"🔗 Ссылка для входа в веб-панель:\n{link}\n\n"
            f"Ссылка действительна 5 минут и может быть использована один раз.",
            disable_web_page_preview=False,
        )
