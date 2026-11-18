"""Тесты утилит времени: UTC, Europe/Kyiv, переходы на летнее/зимнее время."""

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


def test_utc_to_local_kyiv_offset() -> None:
    """UTC+2 (зима) / UTC+3 (лето) для Европы/Киев."""
    with freeze_time("2026-01-15 12:00:00+00:00"):
        local = utc_to_local(now_utc())
        assert local.hour == 14

    with freeze_time("2026-07-15 12:00:00+00:00"):
        local = utc_to_local(now_utc())
        assert local.hour == 15


def test_local_to_utc_roundtrip() -> None:
    """Киевское локальное время (UTC+2 в январе) конвертируется в UTC."""
    kyiv_tz = ZoneInfo("Europe/Kyiv")
    local = datetime(2026, 1, 15, 14, 0, 0, tzinfo=kyiv_tz)  # noqa: DTZ001
    utc = local_to_utc(local)
    assert utc.hour == 12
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
    formatted = format_local(dt, "%d.%m.%Y %H:%M")
    assert formatted == "15.01.2026 14:00"
