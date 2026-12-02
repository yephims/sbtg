"""Аутентификация: волшебная ссылка, сессия в подписанной куке."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.core.security import consume_magic_token, hash_token, sign_session, unsign_session
from app.db.models import User, UserRole
from app.db.repositories.magic_token_repository import MagicTokenRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker
from app.web.templating import templates

router = APIRouter()

SESSION_COOKIE = "sbtg_session"


async def get_current_user(
    request: Request,
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE),
) -> User | None:
    """Получить текущего пользователя из подписанной куки сессии."""
    if session_id is None:
        return None

    user_id_str = unsign_session(session_id)
    if user_id_str is None:
        return None

    try:
        user_id = int(user_id_str)
    except ValueError:
        return None

    async with async_session_maker() as session:
        repo = UserRepository(session)
        user = await repo.get_by_id(user_id)
        if user is None or not user.is_active:
            return None
        return user


async def require_manager_or_admin(current_user: User | None = Depends(get_current_user)) -> User:
    """Проверка роли: только менеджер или администратор."""
    if current_user is None:
        raise HTTPException(status_code=403, detail="Authorization required")
    if current_user.role not in (UserRole.MANAGER, UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Insufficient rights")
    return current_user


async def require_admin(current_user: User | None = Depends(get_current_user)) -> User:
    """Проверка роли: только администратор."""
    if current_user is None:
        raise HTTPException(status_code=403, detail="Authorization required")
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin rights required")
    return current_user


@router.get("/auth/login")
async def login_page(request: Request) -> object:
    """Страница входа: предлагает использовать /panel в боте."""
    return templates.TemplateResponse(
        "login.html",
        {"request": request},
    )


@router.get("/auth/magic")
async def magic_confirm(request: Request, token: str) -> object:
    """Страница подтверждения входа: токен не гасится, чтобы превью Telegram его не съело."""
    return templates.TemplateResponse(
        "magic.html",
        {"request": request, "token": token},
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )


@router.post("/auth/magic")
async def magic_login(request: Request, token: str = Form(...)) -> RedirectResponse:
    """Потребитель волшебной ссылки: погашает токен и устанавливает куку сессии."""
    token_hash = hash_token(token)

    async with async_session_maker() as session:
        repo = MagicTokenRepository(session)
        magic_token = await repo.get_by_hash(token_hash)
        if magic_token is None:
            raise HTTPException(status_code=404, detail="Token not found")

        consumed = await consume_magic_token(session, token_hash=token_hash)
        if not consumed:
            raise HTTPException(status_code=410, detail="Token expired or already used")

        user = await session.get(User, magic_token.user_id)
        if user is None or not user.is_active:
            raise HTTPException(status_code=403, detail="User not active")

        if user.role not in (UserRole.MANAGER, UserRole.ADMIN):
            raise HTTPException(
                status_code=403, detail="Access for managers and administrators only"
            )

        response = RedirectResponse(url="/dashboard", status_code=303)
        signed = sign_session(str(user.id))
        response.set_cookie(
            key=SESSION_COOKIE,
            value=signed,
            httponly=True,
            secure=settings.WEB_BASE_URL.startswith("https://"),
            samesite="lax",
            path="/",
        )
        return response


@router.get("/auth/logout")
async def logout() -> RedirectResponse:
    """Выход: удаляет куку сессии."""
    response = RedirectResponse(url="/auth/login", status_code=302)
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return response
