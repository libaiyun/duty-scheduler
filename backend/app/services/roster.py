from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, ShiftDefinition


async def active_template_for(db: AsyncSession, room_id: int, duty_date: date) -> CycleTemplate | None:
    """找该机房 is_active=true 且 effective_from <= duty_date 的最新模板。"""
    stmt = (
        select(CycleTemplate)
        .where(
            CycleTemplate.room_id == room_id,
            CycleTemplate.is_active.is_(True),
            CycleTemplate.effective_from <= duty_date,
        )
        .order_by(CycleTemplate.effective_from.desc(), CycleTemplate.id.desc())
    )
    return (await db.execute(stmt)).scalars().first()


async def _slots_by_shift_and_seq(db: AsyncSession, tpl: CycleTemplate) -> dict[int, dict[int, list[CycleTemplateSlot]]]:
    """返回 {shift_def_id: {sequence_index: [slots...]}}"""
    rows = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.template_id == tpl.id)
    )).scalars().all()
    out: dict[int, dict[int, list[CycleTemplateSlot]]] = {}
    for s in rows:
        out.setdefault(s.shift_def_id, {}).setdefault(s.sequence_index, []).append(s)
    return out


async def expand_roster(db: AsyncSession, room_id: int, start: date, end: date) -> int:
    """展开 [start, end] 排班；已存在自然键跳过，不覆盖已有业务变更。返回新增条数。"""
    created = 0
    d = start
    while d <= end:
        tpl = await active_template_for(db, room_id, d)
        if tpl is None:
            d += timedelta(days=1)
            continue
        slots_map = await _slots_by_shift_and_seq(db, tpl)
        offset = (d - tpl.effective_from).days

        for shift_def_id, seq_map in slots_map.items():
            shift_len = max(seq_map.keys()) + 1
            seq_idx = offset % shift_len
            target_slots = seq_map.get(seq_idx, [])

            for slot in target_slots:
                exists = (await db.execute(
                    select(DutyShift.id).where(
                        DutyShift.room_id == room_id,
                        DutyShift.duty_date == d,
                        DutyShift.shift_def_id == slot.shift_def_id,
                        DutyShift.slot_index == slot.person_index,
                    )
                )).scalar_one_or_none()
                if exists:
                    continue
                sh = await db.get(ShiftDefinition, slot.shift_def_id)
                if sh is None:
                    continue
                db.add(DutyShift(
                    room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=slot.person_index,
                    shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                    required_count=sh.required_count, color=sh.color, template_id=tpl.id,
                    original_person_id=slot.person_id, actual_person_id=slot.person_id,
                ))
                created += 1
        d += timedelta(days=1)
    await db.flush()
    return created
