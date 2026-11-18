"""Защищённые маршруты для просмотра фото из media/."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from app.db.models import User
from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
from app.db.session import async_session_maker
from app.web.routers.auth import require_manager_or_admin

router = APIRouter()


@router.get("/photos/{photo_id}")
async def view_photo(
    photo_id: int,
    request: Request,
    current_user: User = Depends(require_manager_or_admin),
) -> FileResponse:
    """Отдать фото по ID с проверкой авторизации."""
    async with async_session_maker() as session:
        repo = ShiftPhotoRepository(session)
        photo = await repo.get_by_id(photo_id)
        if photo is None:
            raise HTTPException(status_code=404, detail="Photo not found")

        file_path = Path(photo.local_path)
        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path

        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=str(file_path),
        media_type="image/jpeg",
        filename=file_path.name,
    )
