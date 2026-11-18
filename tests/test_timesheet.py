"""Тесты для табеля (build_timesheet_xlsx)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.services.timesheet import build_timesheet_xlsx
from app.core.timeutils import utc_to_local


class _Site:
    def __init__(self, name: str):
        self.name = name


class _User:
    def __init__(self, user_id: int, full_name: str, hourly_rate: float = 0.0, is_active: bool = True):
        self.id = user_id
        self.full_name = full_name
        self.hourly_rate = hourly_rate
        self.is_active = is_active


class _Shift:
    def __init__(
        self,
        user_id: int,
        site: _Site,
        start_time: datetime,
        end_time: datetime | None = None,
        description: str | None = None,
    ):
        self.user_id = user_id
        self.site = site
        self.start_time = start_time
        self.end_time = end_time
        self.description = description


def _make_tz_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@pytest.fixture
def workers():
    return [
        _User(1, "Иванов Иван", hourly_rate=100.0, is_active=True),
        _User(2, "Петров Пётр", hourly_rate=150.0, is_active=True),
    ]


def test_timesheet_merged_cells_and_headers(workers):
    """Проверка объединённых ячеек и заголовков."""
    site_a = _Site("Объект А")
    site_b = _Site("Объект Б")

    shifts = [
        _Shift(1, site_a, _make_tz_aware_utc(datetime(2026, 1, 15, 9, 0)), _make_tz_aware_utc(datetime(2026, 1, 15, 17, 0)), description=None),
        _Shift(2, site_b, _make_tz_aware_utc(datetime(2026, 1, 15, 10, 0)), _make_tz_aware_utc(datetime(2026, 1, 15, 14, 0)), description=None),
    ]

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=1)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    # Проверка объединённых ячеек
    merged = [str(r) for r in ws.merged_cells.ranges]
    assert "A1:A2" in merged, f"A1:A2 не найден в {merged}"
    assert "B1:D1" in merged, f"B1:D1 не найден в {merged}"
    assert "E1:G1" in merged, f"E1:G1 не найден в {merged}"

    # Проверка заголовков строки 2
    assert ws["B2"].value == "Объект"
    assert ws["C2"].value == "Часы"
    assert ws["D2"].value == "Сумма"
    assert ws["E2"].value == "Объект"
    assert ws["F2"].value == "Часы"
    assert ws["G2"].value == "Сумма"

    # Проверка имён работников в строке 1
    assert ws["B1"].value == "Иванов Иван"
    assert ws["E1"].value == "Петров Пётр"

    # Проверка количества строк: 2 (шапка+заголовки) + 31 (дни января) + 1 (итого) = 34
    assert ws.max_row == 34, f"Ожидалось 34 строки, получено {ws.max_row}"


def test_timesheet_hours_and_formula(workers):
    """Проверка значений часов и формулы суммы."""
    site_a = _Site("Объект А")
    # Смена 11.5 часов (9:00 - 20:30)
    shifts = [
        _Shift(
            1,
            site_a,
            _make_tz_aware_utc(datetime(2026, 1, 15, 9, 0)),
            _make_tz_aware_utc(datetime(2026, 1, 15, 20, 30)),
        ),
    ]

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=1)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    # Строка для 15 января = row 3 + 14 = 17
    row = 17
    # Колонка C (Часы для Иванов Иван) = 11.5
    hours_cell = ws.cell(row=row, column=3)
    assert hours_cell.value == 11.5, f"Ожидалось 11.5, получено {hours_cell.value}"
    # Колонка D (Сумма) = формула =C17*100.0 (ставка хранится как float)
    sum_cell = ws.cell(row=row, column=4)
    assert sum_cell.value == "=C17*100.0", f"Ожидалась формула =C17*100.0, получено {sum_cell.value}"


def test_timesheet_local_date(workers):
    """Смена в 23:30 по Киеву попадает на день начала (не на следующий день по UTC)."""
    site_a = _Site("Объект А")
    # 23:30 по Киеву (UTC+2 в октябре) = 21:30 UTC 15 января -> локальная дата 15 января
    # Но в январе UTC+2, так что 23:30 Kyiv = 21:30 UTC
    start_kyiv = datetime(2026, 1, 15, 23, 30, tzinfo=timezone(timedelta(hours=2)))
    start_utc = start_kyiv.astimezone(timezone.utc)

    shifts = [
        _Shift(1, site_a, start_utc),
    ]

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=1)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    # Смена должна быть в дне 15 (строка 17), а не 16
    row_15 = 17
    row_16 = 18
    proj_col = 2  # Колонка B для Иванов Иван

    assert ws.cell(row=row_15, column=proj_col).value == "Объект А", \
        f"Ожидался объект в строке 15 (день 15), получено: {ws.cell(row=row_15, column=proj_col).value}"
    assert ws.cell(row=row_16, column=proj_col).value is None, \
        f"Строка 16 (день 16) должна быть пустая, получено: {ws.cell(row=row_16, column=proj_col).value}"


def test_timesheet_unclosed_shift(workers):
    """Незакрытая смена: объект есть, часов нет."""
    site_a = _Site("Объект А")
    shifts = [
        _Shift(1, site_a, _make_tz_aware_utc(datetime(2026, 1, 10, 9, 0)), end_time=None),
    ]

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=1)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    row = 3 + 9  # день 10 -> строка 12
    proj_cell = ws.cell(row=row, column=2)
    hrs_cell = ws.cell(row=row, column=3)

    assert proj_cell.value == "Объект А", f"Ожидался объект, получено: {proj_cell.value}"
    assert hrs_cell.value is None, f"Часы должны быть None для незакрытой смены, получено: {hrs_cell.value}"


def test_timesheet_two_shifts_same_day(workers):
    """Две смены за день: часы суммируются, объекты через запятую."""
    site_a = _Site("Объект А")
    site_b = _Site("Объект Б")

    shifts = [
        _Shift(1, site_a, _make_tz_aware_utc(datetime(2026, 1, 10, 9, 0)), _make_tz_aware_utc(datetime(2026, 1, 10, 13, 0))),  # 4 ч
        _Shift(1, site_b, _make_tz_aware_utc(datetime(2026, 1, 10, 14, 0)), _make_tz_aware_utc(datetime(2026, 1, 10, 17, 0))),  # 3 ч
    ]

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=1)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    row = 3 + 9  # день 10 -> строка 12
    proj_cell = ws.cell(row=row, column=2)
    hrs_cell = ws.cell(row=row, column=3)

    assert proj_cell.value == "Объект А, Объект Б", f"Ожидались объекты через запятую, получено: {proj_cell.value}"
    assert hrs_cell.value == 7.0, f"Ожидалось 7.0 ч, получено: {hrs_cell.value}"


def test_timesheet_february(workers):
    """Фраль: 28 или 29 строк дней."""
    shifts = []

    data = build_timesheet_xlsx(shifts=shifts, workers=workers, year=2026, month=2)
    wb = load_workbook(BytesIO(data))
    ws = wb.active

    # 2026 не високосный, февраль = 28 дней
    # 2 (шапка) + 28 (дни) + 1 (итого) = 31
    assert ws.max_row == 31, f"Ожидалось 31 строка для февраля 2026, получено {ws.max_row}"

    # Проверка последнего дня (28) в строке 3+27=30
    assert ws.cell(row=30, column=1).value == 28
