from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplateSlot, CycleTemplateVersion, DutyLog, DutyShift, ShiftDefinition
from app.models.enums import DutyStatus
from app.services.roster import active_version_for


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


async def _shift_sequence_map(db: AsyncSession, version: CycleTemplateVersion) -> dict[int, list[CycleTemplateSlot]]:
    """按 shift_def_id 分组返回 slots，每组内部按 sequence_index + person_index 排序。"""
    rows = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.version_id == version.id)
    )).scalars().all()
    out: dict[int, list[CycleTemplateSlot]] = {}
    for s in rows:
        out.setdefault(s.shift_def_id, []).append(s)
    for v in out.values():
        v.sort(key=lambda x: (x.sequence_index, x.person_index))
    return out


async def resort_roster(db: AsyncSession, room_id: int, start: date, days: int = 90,
                        force_version_id: int | None = None) -> list[DutyShift]:
    """按当前生效版本对 [start, start+days) 增量对账，返回被标记冲突的排班行。

    force_version_id: 如果传了，强制用这个版本排所有天（publish 时用）。
    """
    conflicts: list[DutyShift] = []
    forced_version: CycleTemplateVersion | None = None
    if force_version_id is not None:
        forced_version = await db.get(CycleTemplateVersion, force_version_id)

    for offset in range(days):
        d = start + timedelta(days=offset)
        version = forced_version if forced_version is not None else await active_version_for(db, room_id, d)
        if version is None:
            continue
        shift_map = await _shift_sequence_map(db, version)

        existing = (await db.execute(
            select(DutyShift).where(DutyShift.room_id == room_id, DutyShift.duty_date == d)
        )).scalars().all()
        existing_map: dict[tuple[int, int], DutyShift] = {
            (e.shift_def_id, e.slot_index): e for e in existing
        }

        # 遍历所有班次
        for shift_def_id, slots in shift_map.items():
            shift_len = max(s.sequence_index for s in slots) + 1
            seq_idx = offset % shift_len
            desired_by_slot: dict[int, CycleTemplateSlot] = {}
            for s in slots:
                if s.sequence_index == seq_idx:
                    desired_by_slot[s.person_index] = s

            sh = await db.get(ShiftDefinition, shift_def_id)
            for person_index, slot in desired_by_slot.items():
                ds = existing_map.get((shift_def_id, person_index))
                if ds is None:
                    db.add(DutyShift(
                        room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=person_index,
                        shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                        required_count=sh.required_count, color=sh.color,
                        template_id=version.template_id, template_version_id=version.id,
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
                    ds.template_id = version.template_id
                    ds.template_version_id = version.id
                    _snapshot_from(ds, sh)

        # 新版本不再有这个班次的处理
        existing_shift_ids = set(e.shift_def_id for e in existing)
        for shift_def_id in existing_shift_ids - set(shift_map.keys()):
            ds_list = [e for e in existing if e.shift_def_id == shift_def_id]
            for ds in ds_list:
                if await _has_business_ref(db, ds):
                    ds.status = DutyStatus.conflict
                    ds.conflict_reason = "新版本已删除该班次但存在业务引用"
                    conflicts.append(ds)
                else:
                    await db.delete(ds)
    await db.flush()
    return conflicts
