from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import bad_request, conflict, not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import (
    CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyLog, DutyShift, Person,
)
from app.models.enums import DutyStatus, Role
from app.schemas.template import (
    ShiftSequenceOut, TemplateCreateIn, TemplateOut, TemplateVersionOut,
    TemplateVersionSummary, VersionCreateIn, VersionUpdateIn,
)
from app.services.resort import resort_roster
from app.services.templates import validate_and_prepare

router = APIRouter(prefix="/templates", tags=["templates"])
director = require_roles(Role.director)
ALLOWED_DAYS = (30, 90, 180, 365)


def _clamp_start(effective_from: date) -> date:
    """如果 effective_from 在过去，实际从今天开始排。"""
    return max(effective_from, date.today())


async def _load_shifts(db: AsyncSession, version_id: int) -> list[ShiftSequenceOut]:
    slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.version_id == version_id)
    )).scalars().all()
    grouped: dict[int, list[CycleTemplateSlot]] = defaultdict(list)
    for s in slots:
        grouped[s.shift_def_id].append(s)
    out: list[ShiftSequenceOut] = []
    for shift_def_id, g in grouped.items():
        g.sort(key=lambda x: (x.sequence_index, x.person_index))
        groups: list[list[int]] = []
        for s in g:
            while len(groups) <= s.sequence_index:
                groups.append([])
            while len(groups[s.sequence_index]) <= s.person_index:
                groups[s.sequence_index].append(0)
            groups[s.sequence_index][s.person_index] = s.person_id
        out.append(ShiftSequenceOut(shift_def_id=shift_def_id, sequence=[{"persons": p} for p in groups]))
    out.sort(key=lambda x: x.shift_def_id)
    return out


def _summary(v: CycleTemplateVersion, current_id: int | None) -> TemplateVersionSummary:
    return TemplateVersionSummary(
        id=v.id, template_id=v.template_id, version_number=v.version_number,
        parent_version_id=v.parent_version_id, effective_from=str(v.effective_from),
        cycle_days=v.cycle_days, is_draft=v.is_draft, is_current=(v.id == current_id),
        change_note=v.change_note, created_at=v.created_at,
    )


async def _to_out(db: AsyncSession, t: CycleTemplate) -> TemplateOut:
    versions = (await db.execute(
        select(CycleTemplateVersion).where(CycleTemplateVersion.template_id == t.id)
        .order_by(CycleTemplateVersion.version_number)
    )).scalars().all()
    summaries = [_summary(v, t.current_version_id) for v in versions]
    current = next((s for s in summaries if s.is_current), None)
    draft = next((s for s in summaries if s.is_draft), None)
    return TemplateOut(
        id=t.id, room_id=t.room_id, name=t.name, description=t.description,
        current_version_id=t.current_version_id, current_version=current,
        has_draft=draft is not None, draft_version=draft, versions=summaries,
    )


async def _max_version_number(db: AsyncSession, template_id: int) -> int:
    row = (await db.execute(
        select(func.max(CycleTemplateVersion.version_number)).where(
            CycleTemplateVersion.template_id == template_id
        )
    )).scalar()
    return row or 0


async def _ensure_no_draft(db: AsyncSession, template_id: int) -> None:
    """保证每个模板至多一个未发布草稿。"""
    exists = (await db.execute(
        select(CycleTemplateVersion.id).where(
            CycleTemplateVersion.template_id == template_id,
            CycleTemplateVersion.is_draft.is_(True),
        )
    )).scalars().first()
    if exists:
        raise conflict("该模板已有未发布草稿，请先发布或放弃后再试")


async def _get_template(db: AsyncSession, template_id: int, actor: Person) -> CycleTemplate:
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    return t


async def _get_version(db: AsyncSession, version_id: int, actor: Person) -> CycleTemplateVersion:
    v = await db.get(CycleTemplateVersion, version_id)
    if not v:
        raise not_found("版本不存在")
    ensure_room_access(actor, (await db.get(CycleTemplate, v.template_id)).room_id)
    return v


# ---- 模板 ----

@router.get("", response_model=TemplateOut | None)
async def get_template(room_id: int | None = None, db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(director)):
    """获取当前机房的模板（含版本摘要列表）。一个机房唯一模板；尚未配置时返回 null。"""
    rid = resolve_room(actor, room_id)
    t = (await db.execute(
        select(CycleTemplate).where(CycleTemplate.room_id == rid)
    )).scalars().first()
    if not t:
        return None
    ensure_room_access(actor, t.room_id)
    return await _to_out(db, t)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_template(body: TemplateCreateIn, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    """Wizard 初始化：建模板 + v1（直接发布）。一个机房只能有一个模板。"""
    rid = resolve_room(actor, None)
    existing = (await db.execute(
        select(CycleTemplate.id).where(CycleTemplate.room_id == rid)
    )).scalars().first()
    if existing:
        raise conflict("该机房已存在排班模板，请直接编辑版本")
    cycle_days, slot_objs = await validate_and_prepare(db, rid, body.shifts)
    t = CycleTemplate(room_id=rid, name=body.name, description=body.description, created_by=actor.id)
    db.add(t)
    await db.flush()
    v1 = CycleTemplateVersion(
        template_id=t.id, version_number=1, parent_version_id=None,
        effective_from=date.fromisoformat(body.effective_from), cycle_days=cycle_days,
        is_draft=False, change_note=body.change_note or "初始版本", created_by=actor.id,
    )
    db.add(v1)
    await db.flush()
    t.current_version_id = v1.id
    for s in slot_objs:
        s.version_id = v1.id
        db.add(s)
    await db.flush()
    # 初始化即发布 v1：展开 90 天排班
    start = _clamp_start(v1.effective_from)
    await resort_roster(db, rid, start, days=90, force_version_id=v1.id)
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)


# ---- 版本 ----

@router.get("/{template_id}/versions/{version_id}", response_model=TemplateVersionOut)
async def get_version(template_id: int, version_id: int, db: AsyncSession = Depends(get_session),
                      actor: Person = Depends(director)):
    v = await _get_version(db, version_id, actor)
    return TemplateVersionOut(**_summary(v, (await _get_template(db, template_id, actor)).current_version_id).__dict__,
                              shifts=await _load_shifts(db, v.id))


@router.post("/{template_id}/versions", response_model=TemplateVersionOut, status_code=201)
async def create_version(template_id: int, body: VersionCreateIn, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(director)):
    """从 current 复制创建草稿 v(n+1)。"""
    t = await _get_template(db, template_id, actor)
    await _ensure_no_draft(db, t.id)
    cycle_days, slot_objs = await validate_and_prepare(db, t.room_id, body.shifts)
    new_num = (await _max_version_number(db, t.id)) + 1
    v = CycleTemplateVersion(
        template_id=t.id, version_number=new_num, parent_version_id=t.current_version_id,
        effective_from=date.fromisoformat(body.effective_from), cycle_days=cycle_days,
        is_draft=True, change_note=body.change_note, created_by=actor.id,
    )
    db.add(v)
    await db.flush()
    for s in slot_objs:
        s.version_id = v.id
        db.add(s)
    await db.commit()
    await db.refresh(v)
    return TemplateVersionOut(**_summary(v, t.current_version_id).__dict__,
                              shifts=await _load_shifts(db, v.id))


@router.patch("/{template_id}/versions/{version_id}", response_model=TemplateVersionOut)
async def update_version(template_id: int, version_id: int, body: VersionUpdateIn,
                         db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    """修改草稿。已发布版本不可改。"""
    v = await _get_version(db, version_id, actor)
    if not v.is_draft:
        raise conflict("已发布版本不可修改，请创建新草稿")
    if body.effective_from is not None:
        v.effective_from = date.fromisoformat(body.effective_from)
    if body.change_note is not None:
        v.change_note = body.change_note
    if body.shifts is not None:
        cycle_days, slot_objs = await validate_and_prepare(db, v.template_id, body.shifts)
        await db.execute(CycleTemplateSlot.__table__.delete().where(CycleTemplateSlot.version_id == v.id))
        for s in slot_objs:
            s.version_id = v.id
            db.add(s)
        v.cycle_days = cycle_days
    await db.commit()
    await db.refresh(v)
    t = await _get_template(db, template_id, actor)
    return TemplateVersionOut(**_summary(v, t.current_version_id).__dict__,
                              shifts=await _load_shifts(db, v.id))


@router.delete("/{template_id}/versions/{version_id}", status_code=204)
async def delete_version(template_id: int, version_id: int, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(director)):
    """删除草稿。已发布版本不可删（保留历史）。"""
    v = await _get_version(db, version_id, actor)
    if not v.is_draft:
        raise conflict("已发布版本不可删除，历史版本需保留用于回溯")
    await db.execute(CycleTemplateSlot.__table__.delete().where(CycleTemplateSlot.version_id == v.id))
    await db.delete(v)
    await db.commit()
    return Response(status_code=204)


@router.post("/{template_id}/versions/{version_id}/publish")
async def publish_version(template_id: int, version_id: int, days: int = 90,
                          db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    """发布草稿：设为 current + 重排。"""
    if days not in ALLOWED_DAYS:
        raise bad_request("days 必须是 30/90/180/365 之一")
    v = await _get_version(db, version_id, actor)
    if not v.is_draft:
        raise conflict("该版本已发布")
    t = await _get_template(db, template_id, actor)
    actual_start = _clamp_start(v.effective_from)
    conflicts = await resort_roster(db, t.room_id, actual_start, days=days, force_version_id=v.id)
    v.is_draft = False
    t.current_version_id = v.id
    await db.commit()
    end = actual_start + timedelta(days=days - 1)
    return {"conflict_count": len(conflicts), "conflict_ids": [c.id for c in conflicts],
            "actual_start": actual_start.isoformat(), "end_date": str(end), "days": days,
            "version_number": v.version_number}


@router.post("/{template_id}/versions/{version_id}/apply-preview")
async def apply_preview(template_id: int, version_id: int, days: int = 90,
                        db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    """只读预览（草稿也能预览）。"""
    if days not in ALLOWED_DAYS:
        raise bad_request("days 必须是 30/90/180/365 之一")
    v = await _get_version(db, version_id, actor)
    t = await _get_template(db, template_id, actor)
    preset_start = v.effective_from
    actual_start = _clamp_start(preset_start)
    end = actual_start + timedelta(days=days - 1)
    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == t.room_id,
            DutyShift.duty_date >= actual_start, DutyShift.duty_date <= end,
        )
    )).scalars().all()
    coverage_count = len(rows)
    log_shift_ids: set[int] = set()
    if rows:
        log_shift_ids = set((await db.execute(
            select(DutyLog.duty_shift_id).where(DutyLog.duty_shift_id.in_([r.id for r in rows]))
        )).scalars().all())
    conflict_dates: set = set()
    conflict_count = 0
    for r in rows:
        has_ref = (
            r.status != DutyStatus.scheduled
            or any([r.leave_request_id, r.coverage_id, r.swap_request_id, r.substitute_request_id])
            or r.id in log_shift_ids
        )
        if has_ref:
            conflict_count += 1
            conflict_dates.add(r.duty_date)
    return {
        "preset_effective_from": str(preset_start), "actual_start": str(actual_start),
        "end_date": str(end), "skipped_past_days": (actual_start - preset_start).days,
        "conflict_count": conflict_count, "conflict_days": len(conflict_dates),
        "coverage_count": coverage_count, "days": days,
    }


@router.post("/{template_id}/versions/{version_id}/restore", response_model=TemplateVersionOut, status_code=201)
async def restore_version(template_id: int, version_id: int, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    """从历史版本复制创建新草稿（回滚入口）。"""
    src = await _get_version(db, version_id, actor)
    if src.is_draft:
        raise bad_request("不能从草稿恢复")
    t = await _get_template(db, template_id, actor)
    await _ensure_no_draft(db, t.id)
    new_num = (await _max_version_number(db, t.id)) + 1
    src_slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.version_id == src.id)
    )).scalars().all()
    v = CycleTemplateVersion(
        template_id=t.id, version_number=new_num, parent_version_id=t.current_version_id,
        effective_from=src.effective_from, cycle_days=src.cycle_days,
        is_draft=True, change_note=f"从 v{src.version_number} 恢复", created_by=actor.id,
    )
    db.add(v)
    await db.flush()
    for s in src_slots:
        db.add(CycleTemplateSlot(
            version_id=v.id, shift_def_id=s.shift_def_id, sequence_index=s.sequence_index,
            person_index=s.person_index, person_id=s.person_id,
        ))
    await db.commit()
    await db.refresh(v)
    return TemplateVersionOut(**_summary(v, t.current_version_id).__dict__,
                              shifts=await _load_shifts(db, v.id))
