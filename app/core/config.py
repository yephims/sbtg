"""Конфигурация приложения из переменных окружения (.env)."""

from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_admin_ids(value: str) -> list[int]:
    """Превращает строку '123,456' в список [123, 456]."""
    if not value or not value.strip():
        return []
    return [int(v) for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    BOT_TOKEN: str
    ADMIN_TELEGRAM_IDS: str = ""
    DATABASE_URL: str
    TIMEZONE: str = "America/New_York"
    WEB_BASE_URL: str
    SECRET_KEY: str
    MEDIA_DIR: str = "./media"
    ENABLE_VOICE: bool = False
    FSM_STORAGE: str = "memory"
    LOG_LEVEL: str = "INFO"

    @property
    def admin_ids_list(self) -> list[int]:
        """ADMIN_TELEGRAM_IDS как список целых чисел."""
        return _parse_admin_ids(self.ADMIN_TELEGRAM_IDS)

    @field_validator("SECRET_KEY")
    @classmethod
    def _validate_secret_key(cls, value: str) -> str:
        if value == "change-me":
            raise ValueError("SECRET_KEY не может быть 'change-me' — сгенерируйте уникальный ключ")
        if len(value) < 32:
            raise ValueError("SECRET_KEY должен быть не короче 32 символов")
        return value

    @field_validator("BOT_TOKEN")
    @classmethod
    def _validate_bot_token(cls, value: str) -> str:
        if not value:
            raise ValueError("BOT_TOKEN не может быть пустым")
        return value


settings = Settings()
