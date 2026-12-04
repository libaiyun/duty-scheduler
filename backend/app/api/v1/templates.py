from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import conflict, not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, Person
from app.models.enums import Role
from app.schemas.template import ShiftSequenceOut, TemplateIn, TemplateOut, TemplatePatch
from app.services.templates import validate_and_prepare

router = APIRouter(prefix="/templates", tags=["templates"])
director = require_roles(Role.director)


async def _to_out(db: AsyncSession, t: CycleTemplate) -> TemplateOut:
    slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.template_id == t.id)
    )).scalars().all()
    grouped: dict[int, list[CycleTemplateSlot]] = defaultdict(list)
    for s in slots:
        grouped[s.shift_def_id].append(s)

    shifts_out: list[ShiftSequenceOut] = []
    for shift_def_id, g in grouped.items():
        g.sort(key=lambda x: (x.sequence_index, x.person_index))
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
        id=t.id, room_id=t.room_id, name=t.name, description=t.description,
        cycle_days=t.cycle_days, effective_from=t.effective_from.isoformat(),
        is_active=t.is_active, roster_in_sync=t.roster_in_sync, created_by=t.created_by,
        shifts=shifts_out,
    )


def _clamp_start(effective_from: date) -> date:
    """如果 effective_from 在过去，实际从今天开始排。"""
    today = date.today()
    return max(effective_from, today)


@router.get("", response_model=list[TemplateOut])
async def list_templates(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(CycleTemplate).order_by(CycleTemplate.is_active.desc(), CycleTemplate.id.desc())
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

    t = CycleTemplate(
        room_id=rid, name=body.name, description=body.description,
        cycle_days=cycle_days, effective_from=date.fromisoformat(body.effective_from),
        is_active=False, created_by=actor.id,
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


@router.patch("/{template_id}", response_model=TemplateOut)
async def patch_tpl(template_id: int, body: TemplatePatch, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    if body.name is not None:
        t.name = body.name
    if body.description is not None:
        t.description = body.description
    if body.effective_from is not None:
        t.effective_from = date.fromisoformat(body.effective_from)
    if body.shifts is not None:
        cycle_days, slot_objs = await validate_and_prepare(db, t.room_id, body.shifts)
        # 删旧 slots，重建
        await db.execute(CycleTemplateSlot.__table__.delete().where(CycleTemplateSlot.template_id == template_id))
        for s in slot_objs:
            s.template_id = t.id
            db.add(s)
        t.cycle_days = cycle_days
        t.roster_in_sync = False  # 序列改了但排班没重排 → 标记不同步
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

    actual_start = _clamp_start(t.effective_from)
    conflicts = await resort_roster(db, t.room_id, actual_start, days=90, force_template_id=t.id)

    # 激活这个模板，同机房其他全部停（和 resort 一起 commit）
    await db.execute(
        update(CycleTemplate).where(CycleTemplate.room_id == t.room_id).values(is_active=False)
    )
    t.is_active = True
    t.roster_in_sync = True  # 重排完 = 模板和排班同步

    await db.commit()
    return {"conflict_count": len(conflicts), "conflict_ids": [c.id for c in conflicts],
            "actual_start": actual_start.isoformat()}


@router.post("/{template_id}/apply-preview")
async def apply_preview(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    """只读预览：返回影响面数字和实际展开日期。"""
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)

    preset_start = t.effective_from
    actual_start = _clamp_start(preset_start)
    end = actual_start + timedelta(days=89)

    total_shifts = await db.execute(
        select(func.count()).select_from(DutyShift).where(
            DutyShift.room_id == t.room_id,
            DutyShift.duty_date >= actual_start,
            DutyShift.duty_date <= end,
        )
    )
    coverage_count = total_shifts.scalar() or 0

    return {
        "preset_effective_from": str(preset_start),
        "actual_start": str(actual_start),
        "end_date": str(end),
        "skipped_past_days": (actual_start - preset_start).days,
        "conflict_count": 0,
        "conflict_days": 0,
        "coverage_count": coverage_count,
    }


@router.delete("/{template_id}", status_code=204)
async def delete_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    if t.is_active:
        raise conflict("当前正在使用的模板不可删除，请先应用其他模板")
    await db.execute(
        CycleTemplateSlot.__table__.delete().where(CycleTemplateSlot.template_id == template_id)
    )
    await db.delete(t)
    await db.commit()
    return Response(status_code=204)
