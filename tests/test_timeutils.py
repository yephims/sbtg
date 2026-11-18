"""Тесты утилит времени: UTC, America/New_York, переходы на летнее/зимнее время."""

from __future__ import annotations

from datetime import datetime, timezone  # noqa: UP017
from zoneinfo import ZoneInfo

from freezegun import freeze_time

from app.core.timeutils import (
    ensure_utc,
    format_local,
    local_to_utc,
    now_utc,
    utc_to_local,
)


def test_now_utc_is_timezone_aware() -> None:
    dt = now_utc()
    assert dt.tzinfo is not None
    assert dt.utcoffset().total_seconds() == 0


def test_utc_to_local_new_york_offset() -> None:
    """UTC-5 (EST, зима) / UTC-4 (EDT, лето) для восточного времени США."""
    with freeze_time("2026-01-15 12:00:00+00:00"):
        local = utc_to_local(now_utc())
        assert local.hour == 7

    with freeze_time("2026-07-15 12:00:00+00:00"):
        local = utc_to_local(now_utc())
        assert local.hour == 8


def test_local_to_utc_roundtrip() -> None:
    """Восточное локальное время (UTC-5 в январе) конвертируется в UTC."""
    eastern_tz = ZoneInfo("America/New_York")
    local = datetime(2026, 1, 15, 14, 0, 0, tzinfo=eastern_tz)  # noqa: DTZ001
    utc = local_to_utc(local)
    assert utc.hour == 19
    assert utc.utcoffset().total_seconds() == 0


def test_ensure_utc_naive_becomes_utc() -> None:
    naive = datetime(2026, 1, 15, 12, 0, 0)  # noqa: DTZ001
    result = ensure_utc(naive)
    assert result.tzinfo is not None
    assert result.hour == 12


def test_ensure_utc_already_utc_unchanged() -> None:
    aware = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)  # noqa: DTZ001, UP017
    result = ensure_utc(aware)
    assert result == aware


def test_format_local() -> None:
    dt = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)  # noqa: DTZ001, UP017
    formatted = format_local(dt, "%m/%d/%Y %H:%M")
    assert formatted == "01/15/2026 07:00"
