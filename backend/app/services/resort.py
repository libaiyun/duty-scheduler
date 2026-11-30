from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplate, CycleTemplateSlot, DutyLog, DutyShift, ShiftDefinition
from app.models.enums import DutyStatus
from app.services.roster import active_template_for, compute_day_index


async def _has_business_ref(db: AsyncSession, ds: DutyShift) -> bool:
    if ds.status != DutyStatus.scheduled:
        return True
    if any([ds.leave_request_id, ds.coverage_id, ds.swap_request_id, ds.substitute_request_id]):
        return True
    log_id = (await db.execute(select(DutyLog.id).where(DutyLog.duty_shift_id == ds.id))).scalar_one_or_none()
    return log_id is not None


def _snapshot_from(ds: DutyShift, sh: ShiftDefinition) -> None:
    ds.shift_name, ds.start_time, ds.end_time = sh.name, sh.start_time, sh.end_time
    ds.required_count, ds.color = sh.required_count, sh.color


async def resort_roster(db: AsyncSession, room_id: int, start: date, days: int = 90) -> list[DutyShift]:
    """按当前生效模板对 [start, start+days) 增量对账，返回被标记冲突的排班行。"""
    conflicts: list[DutyShift] = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        tpl = await active_template_for(db, room_id, d)
        if tpl is None:
            continue
        day_index = compute_day_index(tpl.effective_from, d, tpl.cycle_days)
        slots = (await db.execute(
            select(CycleTemplateSlot).where(
                CycleTemplateSlot.template_id == tpl.id,
                CycleTemplateSlot.day_index == day_index,
            )
        )).scalars().all()
        desired = {(s.shift_def_id, s.slot_index): s for s in slots}

        existing = (await db.execute(
            select(DutyShift).where(DutyShift.room_id == room_id, DutyShift.duty_date == d)
        )).scalars().all()
        existing_map = {(e.shift_def_id, e.slot_index): e for e in existing}

        for key, slot in desired.items():
            sh = await db.get(ShiftDefinition, slot.shift_def_id)
            ds = existing_map.get(key)
            if ds is None:
                db.add(DutyShift(
                    room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=slot.slot_index,
                    shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                    required_count=sh.required_count, color=sh.color, template_id=tpl.id,
                    original_person_id=slot.person_id, actual_person_id=slot.person_id,
                ))
                continue
            if await _has_business_ref(db, ds):
                ds.status = DutyStatus.conflict
                ds.conflict_reason = "该班次存在业务引用，需人工处理"
                conflicts.append(ds)
            else:
                ds.original_person_id = slot.person_id
                ds.actual_person_id = slot.person_id
                ds.template_id = tpl.id
                _snapshot_from(ds, sh)

        for key, ds in existing_map.items():
            if key in desired:
                continue
            if await _has_business_ref(db, ds):
                ds.status = DutyStatus.conflict
                ds.conflict_reason = "新模板已删除该班次但存在业务引用"
                conflicts.append(ds)
            else:
                await db.delete(ds)
    await db.flush()
    return conflicts
