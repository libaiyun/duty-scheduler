from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, ShiftDefinition
from app.models.enums import TemplateStatus


def compute_day_index(effective_from: date, duty_date: date, cycle_days: int) -> int:
    return (duty_date - effective_from).days % cycle_days + 1


async def active_template_for(db: AsyncSession, room_id: int, duty_date: date) -> CycleTemplate | None:
    stmt = (
        select(CycleTemplate)
        .where(
            CycleTemplate.room_id == room_id,
            CycleTemplate.status == TemplateStatus.active,
            CycleTemplate.effective_from <= duty_date,
        )
        .order_by(CycleTemplate.effective_from.desc(), CycleTemplate.version.desc())
    )
    return (await db.execute(stmt)).scalars().first()


async def expand_roster(db: AsyncSession, room_id: int, start: date, end: date) -> int:
    """展开 [start, end] 排班；已存在自然键跳过，不覆盖已有业务变更。返回新增条数。"""
    created = 0
    d = start
    while d <= end:
        tpl = await active_template_for(db, room_id, d)
        if tpl is None:
            d += timedelta(days=1)
            continue
        day_index = compute_day_index(tpl.effective_from, d, tpl.cycle_days)
        slots = (await db.execute(
            select(CycleTemplateSlot).where(
                CycleTemplateSlot.template_id == tpl.id,
                CycleTemplateSlot.day_index == day_index,
            )
        )).scalars().all()
        for slot in slots:
            exists = (await db.execute(
                select(DutyShift.id).where(
                    DutyShift.room_id == room_id,
                    DutyShift.duty_date == d,
                    DutyShift.shift_def_id == slot.shift_def_id,
                    DutyShift.slot_index == slot.slot_index,
                )
            )).scalar_one_or_none()
            if exists:
                continue
            sh = await db.get(ShiftDefinition, slot.shift_def_id)
            if sh is None:
                continue
            db.add(DutyShift(
                room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=slot.slot_index,
                shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                required_count=sh.required_count, color=sh.color, template_id=tpl.id,
                original_person_id=slot.person_id, actual_person_id=slot.person_id,
            ))
            created += 1
        d += timedelta(days=1)
    await db.flush()
    return created
