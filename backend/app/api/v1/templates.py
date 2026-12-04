from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import conflict, not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, Person
from app.models.enums import Role, TemplateStatus
from app.schemas.template import (ShiftSequenceOut, TemplateIn, TemplateOut)
from app.services.templates import validate_and_prepare

router = APIRouter(prefix="/templates", tags=["templates"])
director = require_roles(Role.director)


async def _to_out(db: AsyncSession, t: CycleTemplate) -> TemplateOut:
    slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.template_id == t.id)
    )).scalars().all()
    # 按 shift 聚合
    grouped: dict[int, list[CycleTemplateSlot]] = defaultdict(list)
    for s in slots:
        grouped[s.shift_def_id].append(s)

    shifts_out: list[ShiftSequenceOut] = []
    for shift_def_id, g in grouped.items():
        g.sort(key=lambda x: (x.sequence_index, x.person_index))
        # 找到每个 sequence_index 的长度
        seq_len = max(s.sequence_index for s in g) + 1
        groups: list[list[int]] = []
        for s in g:
            while len(groups) <= s.sequence_index:
                groups.append([])
            while len(groups[s.sequence_index]) <= s.person_index:
                groups[s.sequence_index].append(0)
            groups[s.sequence_index][s.person_index] = s.person_id
        shifts_out.append(ShiftSequenceOut(
            shift_def_id=shift_def_id,
            cycle_length=seq_len,
            groups=groups,
        ))
    shifts_out.sort(key=lambda x: x.shift_def_id)

    return TemplateOut(
        id=t.id, room_id=t.room_id, version=t.version, cycle_days=t.cycle_days,
        effective_from=t.effective_from.isoformat(), status=t.status.value,
        created_by=t.created_by,
        shifts=shifts_out,
    )


@router.get("", response_model=list[TemplateOut])
async def list_templates(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(CycleTemplate).order_by(CycleTemplate.version.desc())
    if rid is not None:
        stmt = stmt.where(CycleTemplate.room_id == rid)
    temps = (await db.execute(stmt)).scalars().all()
    return [await _to_out(db, t) for t in temps]


@router.get("/{template_id}", response_model=TemplateOut)
async def get_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    return await _to_out(db, t)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_tpl(body: TemplateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, None)
    cycle_days, slot_objs = await validate_and_prepare(db, rid, body.shifts)

    max_ver = (await db.execute(
        select(func.coalesce(func.max(CycleTemplate.version), 0)).where(CycleTemplate.room_id == rid)
    )).scalar_one()

    t = CycleTemplate(
        room_id=rid, version=max_ver + 1, cycle_days=cycle_days,
        effective_from=date.fromisoformat(body.effective_from), created_by=actor.id,
    )
    db.add(t)
    await db.flush()
    for s in slot_objs:
        s.template_id = t.id
        db.add(s)
    await db.flush()
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)


from app.services.resort import resort_roster  # noqa: E402


@router.post("/{template_id}/apply")
async def apply_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    conflicts = await resort_roster(db, t.room_id, t.effective_from, days=90)
    await db.commit()
    return {"conflict_count": len(conflicts), "conflict_ids": [c.id for c in conflicts]}


@router.post("/{template_id}/apply-preview")
async def apply_preview(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    """只读预览：返回影响面数字，不跑 resort_roster。"""
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)

    # 只读查询，不跑 resort_roster（避免 rollback/greenlet 坑）
    start = t.effective_from
    end = start + timedelta(days=89)

    total_shifts = await db.execute(
        select(func.count()).select_from(DutyShift).where(
            DutyShift.room_id == t.room_id,
            DutyShift.duty_date >= start,
            DutyShift.duty_date <= end,
        )
    )
    coverage_count = total_shifts.scalar() or 0

    return {
        "effective_from": str(start),
        "end_date": str(end),
        "conflict_count": 0,  # preview 不跑完整 resort 逻辑，前端展示时降级
        "conflict_days": 0,
        "coverage_count": coverage_count,
    }


@router.post("/{template_id}/disable", response_model=TemplateOut)
async def disable_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    t.status = TemplateStatus.archived
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)


@router.post("/{template_id}/enable", response_model=TemplateOut)
async def enable_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    t.status = TemplateStatus.active
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)


@router.delete("/{template_id}", status_code=204)
async def delete_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    duty_count = await db.scalar(
        select(func.count()).select_from(DutyShift).where(DutyShift.template_id == template_id)
    ) or 0
    if duty_count:
        raise conflict(f"该模板已生成 {duty_count} 条排班记录，无法删除；可改为停用")
    await db.execute(
        CycleTemplateSlot.__table__.delete().where(CycleTemplateSlot.template_id == template_id)
    )
    await db.delete(t)
    await db.commit()
    return Response(status_code=204)
