"""Тесты конфигурации приложения."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from app.core.config import Settings


def test_defaults_from_env_example() -> None:
    """Все ключи из .env.example читаются без ошибок."""
    env = {
        "BOT_TOKEN": "123456:TEST-TOKEN",
        "ADMIN_TELEGRAM_IDS": "123456789",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "TIMEZONE": "America/New_York",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
        "MEDIA_DIR": "./media",
        "ENABLE_VOICE": "false",
        "FSM_STORAGE": "memory",
        "LOG_LEVEL": "INFO",
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.BOT_TOKEN == "123456:TEST-TOKEN"
    assert settings.admin_ids_list == [123456789]
    assert settings.DATABASE_URL == env["DATABASE_URL"]
    assert settings.TIMEZONE == "America/New_York"
    assert settings.WEB_BASE_URL == "http://localhost:8000"
    assert settings.SECRET_KEY == "a" * 32
    assert settings.MEDIA_DIR == "./media"
    assert settings.ENABLE_VOICE is False
    assert settings.FSM_STORAGE == "memory"
    assert settings.LOG_LEVEL == "INFO"


def test_admin_ids_multiple() -> None:
    """Несколько админов через запятую парсятся в список int."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "111,222,333",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == [111, 222, 333]


def test_admin_ids_empty() -> None:
    """Пустые ADMIN_TELEGRAM_IDS — это пустой список."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == []


def test_secret_key_change_me_rejected() -> None:
    """SECRET_KEY = 'change-me' запрещён."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "change-me",
    }
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ValueError, match="change-me"):
            Settings()


def test_secret_key_too_short_rejected() -> None:
    """SECRET_KEY короче 32 символов запрещён."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "short",
    }
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ValueError, match="32"):
            Settings()


def test_bot_token_empty_rejected() -> None:
    """Пустой BOT_TOKEN запрещён."""
    env = {
        "BOT_TOKEN": "",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(ValueError):
            Settings()


def test_admin_ids_list_empty_string() -> None:
    """Пустая строка ADMIN_TELEGRAM_IDS — пустой список."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == []


def test_admin_ids_list_spaces() -> None:
    """Пробелы вокруг ID игнорируются."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": " 111 , 222 ,333 ",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == [111, 222, 333]


def test_admin_ids_list_single() -> None:
    """Один ID без запятой."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "42",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == [42]


def test_admin_ids_list_multiple() -> None:
    """Несколько ID через запятую."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "111,222,333",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == [111, 222, 333]


def test_admin_ids_list_from_env_example_format() -> None:
    """Формат как в .env.example: '123456789'."""
    env = {
        "BOT_TOKEN": "123456:TEST",
        "ADMIN_TELEGRAM_IDS": "123456789",
        "DATABASE_URL": "postgresql+asyncpg://tracker:tracker@db:5432/tracker",
        "WEB_BASE_URL": "http://localhost:8000",
        "SECRET_KEY": "a" * 32,
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
    assert settings.admin_ids_list == [123456789]
