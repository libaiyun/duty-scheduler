from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DutyShift, Person, ShiftDefinition
from app.models.enums import DutyMark, DutyStatus


def month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
    return start, end


def _kind(ds: DutyShift, person_id: int) -> str | None:
    """返回该排班行对某人的考勤归属：duty/cover/substitute/leave，不归属返回 None。"""
    if ds.actual_person_id == person_id:
        if ds.status == DutyStatus.leave_pending:
            return None
        if ds.mark == DutyMark.cover:
            return "cover"
        if ds.mark == DutyMark.substitute:
            return "substitute"
        return "duty"
    if ds.original_person_id == person_id and ds.status == DutyStatus.covered:
        return "leave"
    return None


async def monthly(db: AsyncSession, room_id: int, year: int, month: int) -> dict:
    start, end = month_range(year, month)
    persons = (await db.execute(
        select(Person).where(Person.room_id == room_id).order_by(Person.id)
    )).scalars().all()
    defs = (await db.execute(
        select(ShiftDefinition).where(ShiftDefinition.room_id == room_id)
        .order_by(ShiftDefinition.start_time)
    )).scalars().all()
    shifts = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == room_id,
            DutyShift.duty_date >= start,
            DutyShift.duty_date < end,
        )
    )).scalars().all()

    rows = []
    for p in persons:
        duty: dict[str, int] = defaultdict(int)
        leave = cover = substitute = 0
        for ds in shifts:
            kind = _kind(ds, p.id)
            if kind is None:
                continue
            if kind == "leave":
                leave += 1
            elif kind == "cover":
                cover += 1
                duty[str(ds.shift_def_id)] += 1
            elif kind == "substitute":
                substitute += 1
                duty[str(ds.shift_def_id)] += 1
            else:
                duty[str(ds.shift_def_id)] += 1
        rows.append({
            "person_id": p.id, "name": p.name, "role": p.role.value, "status": p.status.value,
            "duty_counts": dict(duty), "total_duty": sum(duty.values()),
            "leave_count": leave, "cover_count": cover, "substitute_count": substitute,
        })
    columns = [{"id": d.id, "name": d.name, "color": d.color} for d in defs]
    return {"year": year, "month": month, "columns": columns, "rows": rows}


async def person_detail(db: AsyncSession, person: Person, year: int, month: int) -> dict:
    start, end = month_range(year, month)
    shifts = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == person.room_id,
            DutyShift.duty_date >= start,
            DutyShift.duty_date < end,
        ).order_by(DutyShift.duty_date, DutyShift.start_time)
    )).scalars().all()
    items = []
    for ds in shifts:
        kind = _kind(ds, person.id)
        if kind is None:
            continue
        items.append({
            "duty_shift_id": ds.id, "duty_date": ds.duty_date.isoformat(),
            "shift_name": ds.shift_name, "kind": kind, "status": ds.status.value,
        })
    return {"person_id": person.id, "name": person.name, "year": year, "month": month, "items": items}
