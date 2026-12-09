import calendar
from datetime import date, time, timedelta
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import DutyShift, Person, Room, ShiftDefinition
from app.models.enums import PersonStatus, Role, ShiftDefStatus

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_WEEKDAY_CN = ["一", "二", "三", "四", "五", "六", "日"]
_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center")
_WRAP_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _hhmm(t: time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def _end_hhmm(t: time) -> str:
    return "24:00" if t.hour == 0 and t.minute == 0 else _hhmm(t)


async def build_roster_workbook(
    db: AsyncSession, room_id: int, month_start: date
) -> tuple[bytes, str]:
    last_day = date(
        month_start.year,
        month_start.month,
        calendar.monthrange(month_start.year, month_start.month)[1],
    )

    room = await db.get(Room, room_id)
    if room is None:
        raise not_found("机房不存在")

    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == room_id,
            DutyShift.duty_date.between(month_start, last_day),
        ).order_by(DutyShift.duty_date, DutyShift.shift_def_id, DutyShift.slot_index)
    )).scalars().all()

    name_ids = {r.original_person_id or r.actual_person_id for r in rows}
    name_ids.discard(None)
    name_by_id: dict[int, str] = {}
    if name_ids:
        people = (await db.execute(select(Person).where(Person.id.in_(name_ids)))).scalars().all()
        name_by_id = {p.id: p.name for p in people}

    shift_cols: dict[int, tuple[str, time, time]] = {}
    for r in rows:
        shift_cols.setdefault(r.shift_def_id, (r.shift_name, r.start_time, r.end_time))
    if not shift_cols:
        defs = (await db.execute(
            select(ShiftDefinition).where(
                ShiftDefinition.room_id == room_id,
                ShiftDefinition.status == ShiftDefStatus.active,
            )
        )).scalars().all()
        for d in defs:
            shift_cols[d.id] = (d.name, d.start_time, d.end_time)
    ordered_shifts = sorted(shift_cols.items(), key=lambda kv: (kv[1][1], kv[0]))

    staff = (await db.execute(
        select(Person).where(
            Person.room_id == room_id,
            Person.status == PersonStatus.active,
            Person.role.in_([Role.director, Role.maintenance]),
        )
    )).scalars().all()
    inspection_names = [
        p.name for p in sorted(staff, key=lambda p: (0 if p.role == Role.director else 1, p.id))
    ]
    inspection_text = " ".join(inspection_names) or None

    names_by_cell: dict[tuple[date, int], list[str]] = {}
    for r in rows:
        pid = r.original_person_id or r.actual_person_id
        name = name_by_id.get(pid) if pid is not None else None
        if name:
            names_by_cell.setdefault((r.duty_date, r.shift_def_id), []).append(name)

    wb = Workbook()
    ws = wb.active
    ws.title = f"{month_start.month}月"

    ncols = 4 + len(ordered_shifts)
    title = f"{month_start.year}年{month_start.month}月{room.name}值班表"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.cell(1, 1, title)
    ws.cell(1, 1).font = Font(name="黑体", size=14, bold=True)
    ws.cell(1, 1).alignment = _CENTER
    for c in range(1, ncols + 1):
        ws.cell(1, c).border = Border(bottom=_THIN)

    headers = ["日期", "星期"]
    headers += [f"{name}\n{_hhmm(st)}--{_end_hhmm(et)}" for _, (name, st, et) in ordered_shifts]
    headers += ["检修班", "备注"]
    ws.row_dimensions[2].height = 30
    for c, text in enumerate(headers, start=1):
        cell = ws.cell(2, c, text)
        cell.font = Font(name="等线", size=12, bold=True)
        cell.alignment = _WRAP_CENTER if 3 <= c <= 2 + len(ordered_shifts) else _CENTER
        cell.border = _BORDER

    row_idx = 3
    day = month_start
    while day <= last_day:
        values: list[object] = [day.day, _WEEKDAY_CN[day.weekday()]]
        for shift_def_id, _ in ordered_shifts:
            values.append(" ".join(names_by_cell.get((day, shift_def_id), [])) or None)
        values.append(inspection_text if day.weekday() < 5 else None)
        values.append(None)
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row_idx, c, value)
            if c == ncols - 1:
                cell.font = Font(name="等线", size=10)
            elif c == ncols:
                cell.font = Font(name="等线", size=11)
            else:
                cell.font = Font(name="等线", size=12)
            cell.alignment = _CENTER
            cell.border = _BORDER
        row_idx += 1
        day += timedelta(days=1)

    widths = {1: 5.6, 2: 6.0}
    for i in range(len(ordered_shifts)):
        widths[3 + i] = 14.0
    widths[ncols - 1] = 22.0
    widths[ncols] = 12.5
    for c, width in widths.items():
        ws.column_dimensions[get_column_letter(c)].width = width

    buf = BytesIO()
    wb.save(buf)
    filename = f"{month_start.year}年{month_start.month}月{room.name}值班表.xlsx"
    return buf.getvalue(), filename
