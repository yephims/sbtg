"""Тест фильтра секретов в логах."""

from __future__ import annotations

import pytest

from app.core.logging import SecretFilter


class MockLogRecord:
    """Имитация loguru Record: поддерживает record["message"] и .message."""

    def __init__(self, message: str) -> None:
        self.message = message

    def __getitem__(self, key: str) -> str:
        if key == "message":
            return self.message
        raise KeyError(key)

    def __setitem__(self, key: str, value: str) -> None:
        if key == "message":
            self.message = value
        else:
            raise KeyError(key)

    def getMessage(self) -> str:
        return self.message


@pytest.mark.parametrize("secret", ["bot-token-123", "super-secret-key-32-chars-long"])
def test_secret_filter_masks_secret(secret: str) -> None:
    """Секрет маскируется в сообщении лога."""
    record = MockLogRecord(f"Using secret {secret} here")
    filt = SecretFilter()
    filt.SECRET_VALUES = {secret}
    assert filt(record)
    assert secret not in record.getMessage()
    assert "***SECRET***" in record.getMessage()


def test_secret_filter_leaves_normal_message() -> None:
    """Обычное сообщение проходит без изменений."""
    record = MockLogRecord("User started shift")
    filt = SecretFilter()
    assert filt(record)
    assert record.getMessage() == "User started shift"


def test_secret_filter_masks_real_settings_secrets() -> None:
    """Реальные BOT_TOKEN и SECRET_KEY из настроек маскируются."""
    from app.core.config import settings

    record = MockLogRecord(
        f"Starting bot with token {settings.BOT_TOKEN} and key {settings.SECRET_KEY}"
    )
    filt = SecretFilter()
    assert filt(record)
    msg = record.getMessage()
    assert settings.BOT_TOKEN not in msg
    assert settings.SECRET_KEY not in msg
    assert "***SECRET***" in msg
