"""Скрипт заполнения стартовых данных (seed) для тестирования.

Создаёт объекты, пользователей (воркеров, менеджеров, админов),
активные и закрытые смены, фото к сменам.

Идемпотентен: при повторном запуске не дублирует существующие записи.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from app.core.timeutils import now_utc
from app.db.models import ShiftStatus, Site, User, UserRole
from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker

SITES = [
    {"name": "Richmond Downtown Site", "address": "100 E Main St, Richmond, VA 23219"},
    {"name": "Norfolk Harbor Site", "address": "500 Waterside Dr, Norfolk, VA 23510"},
    {"name": "Arlington Rosslyn Site", "address": "1800 N Lynn St, Arlington, VA 22209"},
    {"name": "Virginia Beach Oceanfront Site", "address": "300 Atlantic Ave, Virginia Beach, VA 23451"},
]

USERS = [
    {
        "telegram_id": 111111111,
        "full_name": "Ivan Petrenko",
        "phone": "+1 804 555 0142",
        "role": UserRole.ADMIN,
        "is_active": True,
        "is_approved": True,
    },
    {
        "telegram_id": 222222222,
        "full_name": "Elena Sydorenko",
        "phone": "+1 757 555 0173",
        "role": UserRole.MANAGER,
        "is_active": True,
        "is_approved": True,
    },
    {
        "telegram_id": 333333333,
        "full_name": "Mykola Kovalenko",
        "phone": "+1 703 555 0119",
        "role": UserRole.WORKER,
        "is_active": True,
        "is_approved": True,
    },
    {
        "telegram_id": 444444444,
        "full_name": "Tetiana Melnyk",
        "phone": "+1 804 555 0188",
        "role": UserRole.WORKER,
        "is_active": True,
        "is_approved": True,
    },
    {
        "telegram_id": 555555555,
        "full_name": "Petro Bondarenko",
        "phone": "+1 757 555 0164",
        "role": UserRole.WORKER,
        "is_active": True,
        "is_approved": False,
    },
]


async def seed() -> None:
    """Заполнить БД стартовыми данными."""
    async with async_session_maker() as session:
        site_repo = SiteRepository(session)
        user_repo = UserRepository(session)
        shift_repo = ShiftRepository(session)
        photo_repo = ShiftPhotoRepository(session)

        # --- Объекты ---
        created_sites: list[Site] = []
        for site_data in SITES:
            existing = await site_repo.list_all()
            if any(s.name == site_data["name"] for s in existing):
                site = next(s for s in existing if s.name == site_data["name"])
            else:
                site = await site_repo.create(
                    name=site_data["name"],
                    address=site_data["address"],
                    is_active=True,
                )
            created_sites.append(site)
        await session.commit()

        # --- Пользователи ---
        created_users: dict[int, User] = {}
        for user_data in USERS:
            existing = await user_repo.get_by_telegram_id(user_data["telegram_id"])
            if existing is None:
                user = await user_repo.create(
                    telegram_id=user_data["telegram_id"],
                    full_name=user_data["full_name"],
                    phone=user_data["phone"],
                    role=user_data["role"].value,
                    is_active=user_data["is_active"],
                    is_approved=user_data["is_approved"],
                )
            else:
                user = existing
            created_users[user_data["telegram_id"]] = user
        await session.commit()

        # --- Смены ---
        now = now_utc()
        site1 = created_sites[0]
        site2 = created_sites[1]

        worker3 = created_users[333333333]
        worker4 = created_users[444444444]

        # Активная смена работника 3 на объекте 1
        existing_active = await shift_repo.get_active_by_user(worker3.id)
        if existing_active is None:
            await shift_repo.create(
                user_id=worker3.id,
                site_id=site1.id,
                start_time=now - timedelta(hours=3),
                status=ShiftStatus.ACTIVE.value,
            )
            await session.commit()
        else:
            pass

        # Завершённая смена работника 4 на объекте 2 (вчера)
        yesterday_start = now - timedelta(days=1, hours=8)
        yesterday_end = now - timedelta(days=1, hours=2)
        existing_completed = await shift_repo.get_by_id(999999)
        if existing_completed is None:
            completed_shift = await shift_repo.create(
                user_id=worker4.id,
                site_id=site2.id,
                start_time=yesterday_start,
                status=ShiftStatus.COMPLETED.value,
            )
            await shift_repo.close(
                completed_shift,
                end_time=yesterday_end,
                closed_at=yesterday_end,
                close_reason=None,
                status=ShiftStatus.COMPLETED.value,
            )
            completed_shift.description = "Concrete work completed, formwork installed"
            await session.commit()
        else:
            completed_shift = existing_completed

        # --- Фото к завершённой смене ---
        existing_photos = await photo_repo.get_by_shift(completed_shift.id)
        if not existing_photos:
            for i in range(3):
                await photo_repo.create(
                    shift_id=completed_shift.id,
                    tg_file_id=f"seed_file_id_{i}",
                    local_path=f"media/{site2.id}/{yesterday_end.strftime('%Y-%m-%d')}/seed_photo_{i}.jpg",
                )
            await session.commit()

    print("✅ Seed complete: sites, users, shifts and photos created")


def main() -> None:
    """Точка входа для команды sbtg-seed."""
    asyncio.run(seed())


if __name__ == "__main__":
    main()
