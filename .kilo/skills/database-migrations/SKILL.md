---
name: database-migrations
description: Работа со схемой БД PostgreSQL через SQLAlchemy 2 async и Alembic
---

# Skill: database-migrations

## Когда применять
Любое изменение структуры БД: новые таблицы, колонки, индексы, ограничения, enum, типы. Также при создании и применении первой и последующих миграций.

## Порядок действий
1. Описать модель в `app/db/models.py` (SQLAlchemy 2, async, asyncpg), все времена в UTC.
2. Добавить индексы по user_id, site_id, start_time; partial unique index на одну активную смену пользователя.
3. Сгенерировать миграцию: `alembic revision --autogenerate -m "<описание>"`.
4. Проверить сгенерированный файл миграции вручную (нет ли лишних/пропущенных изменений).
5. Применить миграцию: `alembic upgrade head` (локально к PostgreSQL в Docker).
6. Обновить репозитории в `app/db/repositories/` под новые колонки/связи.
7. В коде never использовать `create_all` / автоматическое создание таблиц при запуске — только Alembic.

## Ограничения
- Стек: PostgreSQL 16 (Docker), SQLAlchemy 2.x async + asyncpg, Alembic.
- Все времена хранить в UTC, показывать в таймзоне из конфига (по умолчанию America/New_York).
- Модели: User (telegram_id unique bigint, role enum worker/manager/admin, is_approved), Site, WorkShift, ShiftPhoto.
- У одного пользователя не более одной активной смены (partial unique index).
- Не удалять данные, Docker volumes и миграции без разрешения.
- Секреты (DATABASE_URL) только через `.env`.

## Проверка результата
- `alembic upgrade head` применяется без ошибок к чистой БД.
- `alembic check` / `alembic heads` нет расхождения между моделями и миграциями.
- Частичный уникальный индекс на активную смену работает (вторая активная смена вызывает ошибку БД).
- Тесты на репозитории проходят (старт/стоп смены, запрет двойной смены, подсчёт часов).
- Ruff без ошибок на `app/db/`.
