from math import gcd
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import CycleTemplate, CycleTemplateSlot, Person, ShiftDefinition
from app.models.enums import ShiftDefStatus
from app.schemas.template import ShiftSequenceIn


def lcm(a: int, b: int) -> int:
    return a * b // gcd(a, b)


async def validate_and_prepare(db: AsyncSession, room_id: int, shifts: list[ShiftSequenceIn]) -> tuple[int, list[CycleTemplateSlot]]:
    """校验并展平成 slot 列表，返回 (cycle_days_lcm, slots)"""
    if not shifts:
        raise AppError("empty_shifts", "模板至少需要一个班次", 400)

    # 班次校验
    shift_ids = [s.shift_def_id for s in shifts]
    shifts_obj = {
        s.id: s for s in (await db.execute(
            select(ShiftDefinition).where(ShiftDefinition.id.in_(shift_ids))
        )).scalars().all()
    }
    if len(shifts_obj) != len(shift_ids):
        raise AppError("invalid_shift", "存在无效班次", 400)
    for sid, sh in shifts_obj.items():
        if sh.room_id != room_id:
            raise AppError("cross_room", f"班次「{sh.name}」不属于本机房", 400)
        if sh.status != ShiftDefStatus.active:
            raise AppError("shift_disabled", f"班次「{sh.name}」已停用，不能用于模板", 400)

    # 每个班次的序列长度 & LCM
    lengths: list[int] = []
    for s in shifts:
        lengths.append(len(s.sequence))
    cycle_days = lengths[0]
    for l in lengths[1:]:
        cycle_days = lcm(cycle_days, l)

    # 人员收集
    person_ids = {p for s in shifts for g in s.sequence for p in g.persons}
    persons = {
        p.id: p for p in (await db.execute(select(Person).where(Person.id.in_(person_ids)))).scalars().all()
    }

    slots: list[CycleTemplateSlot] = []
    for s in shifts:
        sh = shifts_obj[s.shift_def_id]
        for seq_idx, group in enumerate(s.sequence):
            if len(group.persons) != sh.required_count:
                raise AppError(
                    "count_mismatch",
                    f"班次「{sh.name}」第 {seq_idx + 1} 组需 {sh.required_count} 人，实际 {len(group.persons)} 人",
                    400,
                )
            for person_idx, pid in enumerate(group.persons):
                p = persons.get(pid)
                if p is None or p.room_id != room_id:
                    raise AppError("invalid_person", "存在无效人员", 400)
                slots.append(CycleTemplateSlot(
                    shift_def_id=s.shift_def_id,
                    sequence_index=seq_idx,
                    person_index=person_idx,
                    person_id=pid,
                ))

    return cycle_days, slots


async def compute_sequence_index(tpl: CycleTemplate, duty_date) -> dict[int, int]:
    """给定模板和日期，返回 {shift_def_id: sequence_index} 映射。
    序列长度由 slots 动态决定（允许不同班次序列长度不同）。"""
    offset = (duty_date - tpl.effective_from).days
    out: dict[int, int] = {}
    # 懒加载 slots 需要 session
    return out  # 占位，由调用方用 slots 现算
