from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import CycleTemplate, CycleTemplateSlot, Person, ShiftDefinition
from app.models.enums import ShiftDefStatus
from app.schemas.template import SlotIn


async def validate_slots(db: AsyncSession, room_id: int, slots: list[SlotIn], cycle_days: int) -> None:
    if not slots:
        raise AppError("empty_slots", "模板至少需要一个排班格", 400)

    for s in slots:
        if s.day_index > cycle_days:
            raise AppError("day_out_of_range", f"第{s.day_index}天超出循环天数 {cycle_days}", 400)

    seen: set[tuple[int, int, int]] = set()
    for s in slots:
        key = (s.day_index, s.shift_def_id, s.slot_index)
        if key in seen:
            raise AppError(
                "duplicate_slot",
                f"第{s.day_index}天 同一班次的岗位 {s.slot_index + 1} 重复配置",
                400,
            )
        seen.add(key)

    shift_ids = {s.shift_def_id for s in slots}
    shifts = {
        s.id: s for s in (await db.execute(
            select(ShiftDefinition).where(ShiftDefinition.id.in_(shift_ids))
        )).scalars().all()
    }
    if len(shifts) != len(shift_ids):
        raise AppError("invalid_shift", "存在无效班次", 400)
    for s in shifts.values():
        if s.room_id != room_id:
            raise AppError("cross_room", "班次不属于本机房", 400)
        if s.status != ShiftDefStatus.active:
            raise AppError("shift_disabled", f"班次「{s.name}」已停用，不能用于新模板", 400)

    person_ids = {s.person_id for s in slots}
    persons = {
        p.id: p for p in (await db.execute(select(Person).where(Person.id.in_(person_ids)))).scalars().all()
    }
    for pid in person_ids:
        p = persons.get(pid)
        if p is None or p.room_id != room_id:
            raise AppError("invalid_person", "存在无效人员", 400)

    # 每个 (day_index, shift_def) 的人数必须等于 required_count
    counts: dict[tuple[int, int], int] = defaultdict(int)
    for s in slots:
        counts[(s.day_index, s.shift_def_id)] += 1
    for s in shifts.values():
        for day in range(1, cycle_days + 1):
            need = s.required_count
            got = counts.get((day, s.id), 0)
            if got and got != need:
                raise AppError("count_mismatch", f"班次「{s.name}」第{day}天需要 {need} 人，当前配置 {got} 人", 400)


async def create_template(db: AsyncSession, room_id: int, cycle_days: int, effective_from, slots: list[SlotIn], created_by: int) -> CycleTemplate:
    await validate_slots(db, room_id, slots, cycle_days)
    # 不归档旧版本：按 effective_from 选取"生效日<=目标日"的最新版本，历史与未来并存
    max_ver = (await db.execute(
        select(func.coalesce(func.max(CycleTemplate.version), 0)).where(CycleTemplate.room_id == room_id)
    )).scalar_one()
    tpl = CycleTemplate(
        room_id=room_id, version=max_ver + 1, cycle_days=cycle_days,
        effective_from=effective_from, created_by=created_by,
    )
    db.add(tpl)
    await db.flush()
    for s in slots:
        db.add(CycleTemplateSlot(template_id=tpl.id, day_index=s.day_index, shift_def_id=s.shift_def_id,
                                 person_id=s.person_id, slot_index=s.slot_index))
    await db.flush()
    return tpl
