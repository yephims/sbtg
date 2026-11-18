"""Генератор табеля в XLSX (чистая функция, без доступа к БД)."""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.core.timeutils import utc_to_local

THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")
NAME_FONT = Font(bold=True, size=12, color="1F6B2A")
HEAD_FONT = Font(bold=True, size=11)
HEAD_FILL = PatternFill("solid", fgColor="F2F2F2")
TOTAL_FONT = Font(bold=True, size=11)


@dataclass
class DayCell:
    projects: list[str] = field(default_factory=list)
    hours: float = 0.0


def build_timesheet_xlsx(shifts, workers, year: int, month: int) -> bytes:
    """Построить табель месяца в XLSX.

    :param shifts: список объектов WorkShift (с подгруженным site)
    :param workers: список объектов User (role=worker, отсортированные по full_name)
    :param year: год
    :param month: месяц
    :return: байты XLSX файла
    """
    # 1) группировка: user_id -> день -> DayCell (день по локальной дате начала смены)
    data: dict[int, dict[int, DayCell]] = defaultdict(lambda: defaultdict(DayCell))
    for s in shifts:
        start_local = utc_to_local(s.start_time)
        if (start_local.year, start_local.month) != (year, month):
            continue
        cell = data[s.user_id][start_local.day]
        site_name = s.site.name if s.site else "—"
        if site_name not in cell.projects:
            cell.projects.append(site_name)
        if s.end_time:
            cell.hours += (s.end_time - s.start_time).total_seconds() / 3600

    days = monthrange(year, month)[1]
    first_row, last_row = 3, 2 + days
    total_row = last_row + 1

    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}-{month:02d}"

    # 2) колонка A — «Day»
    ws.merge_cells("A1:A2")
    ws["A1"] = "Day"
    ws["A1"].font = HEAD_FONT
    ws["A1"].alignment = CENTER
    ws["A1"].border = BORDER
    ws.column_dimensions["A"].width = 7
    for d in range(1, days + 1):
        c = ws.cell(row=first_row + d - 1, column=1, value=d)
        c.font = Font(bold=True)
        c.alignment = CENTER
        c.border = BORDER

    # 3) блок на каждого работника
    for i, w in enumerate(workers):
        col = 2 + i * 3
        rate = float(w.hourly_rate or 0)
        l_proj, l_hrs, l_sum = (get_column_letter(col + k) for k in range(3))

        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + 2)
        n = ws.cell(row=1, column=col, value=w.full_name)
        n.font, n.alignment = NAME_FONT, CENTER

        for k, title in enumerate(("Site", "Hours", "Amount")):
            h = ws.cell(row=2, column=col + k, value=title)
            h.font, h.fill, h.alignment = HEAD_FONT, HEAD_FILL, CENTER
            h.border = BORDER

        ws.column_dimensions[l_proj].width = 14
        ws.column_dimensions[l_hrs].width = 8
        ws.column_dimensions[l_sum].width = 11

        for d in range(1, days + 1):
            row = first_row + d - 1
            dc = data.get(w.id, {}).get(d)
            p = ws.cell(
                row=row, column=col, value=", ".join(dc.projects) if dc else None
            )
            h = ws.cell(
                row=row,
                column=col + 1,
                value=round(dc.hours, 2) if dc and dc.hours else None,
            )
            s_ = ws.cell(
                row=row, column=col + 2, value=f"={l_hrs}{row}*{rate}"
            )
            h.number_format = "0.0#"
            s_.number_format = '"$"#,##0.00'
            for x in (p, h, s_):
                x.alignment = CENTER
                x.border = BORDER

        t0 = ws.cell(row=total_row, column=col, value="Total")
        t1 = ws.cell(
            row=total_row,
            column=col + 1,
            value=f"=SUM({l_hrs}{first_row}:{l_hrs}{last_row})",
        )
        t2 = ws.cell(
            row=total_row,
            column=col + 2,
            value=f"=SUM({l_sum}{first_row}:{l_sum}{last_row})",
        )
        t1.number_format = "0.0#"
        t2.number_format = '"$"#,##0.00'
        for x in (t0, t1, t2):
            x.font = TOTAL_FONT
            x.alignment = CENTER
            x.border = BORDER

    ws.freeze_panes = "B3"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
