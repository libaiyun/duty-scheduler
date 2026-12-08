from datetime import time

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import conflict, not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplateSlot, DutyShift, Person, ShiftDefinition
from app.models.enums import Role, ShiftDefStatus
from app.schemas.shift import ShiftIn, ShiftOut

router = APIRouter(prefix="/shifts", tags=["shifts"])
director = require_roles(Role.director)


def _minutes(s: time, e: time) -> tuple[int, int]:
    """把开始/结束转为分钟区间；结束不晚于开始视为跨天。"""
    start = s.hour * 60 + s.minute
    end = e.hour * 60 + e.minute
    if end <= start:
        end += 24 * 60
    return start, end


def _overlaps(a_start: time, a_end: time, b_start: time, b_end: time) -> bool:
    """判断两个可能跨天的班次区间是否在 24 小时循环内重叠。"""
    a0, a1 = _minutes(a_start, a_end)
    b0, b1 = _minutes(b_start, b_end)
    return any(
        max(a0, b0 + 24 * 60 * k) < min(a1, b1 + 24 * 60 * k)
        for k in (-1, 0, 1)
    )


async def _validate_unique(room_id: int, body: ShiftIn, db: AsyncSession, exclude_id: int | None = None) -> None:
    stmt = select(ShiftDefinition).where(ShiftDefinition.room_id == room_id)
    if exclude_id is not None:
        stmt = stmt.where(ShiftDefinition.id != exclude_id)
    for other in (await db.execute(stmt)).scalars().all():
        if other.name == body.name:
            raise conflict(f"已存在同名班次「{body.name}」")
        if _overlaps(body.start_time, body.end_time, other.start_time, other.end_time):
            raise conflict(f"时间段与班次「{other.name}」重叠")


@router.get("", response_model=list[ShiftOut])
async def list_shifts(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(ShiftDefinition).order_by(ShiftDefinition.start_time)
    if rid is not None:
        stmt = stmt.where(ShiftDefinition.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=ShiftOut, status_code=201)
async def create_shift(body: ShiftIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, body.room_id)
    await _validate_unique(rid, body, db)
    sh = ShiftDefinition(
        room_id=rid, name=body.name, start_time=body.start_time, end_time=body.end_time,
        required_count=body.required_count, color=body.color,
    )
    db.add(sh)
    await db.commit()
    await db.refresh(sh)
    return sh


@router.patch("/{shift_id}", response_model=ShiftOut)
async def update_shift(shift_id: int, body: ShiftIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    await _validate_unique(sh.room_id, body, db, exclude_id=shift_id)
    sh.name, sh.start_time, sh.end_time = body.name, body.start_time, body.end_time
    sh.required_count, sh.color = body.required_count, body.color
    await db.commit()
    await db.refresh(sh)
    return sh


@router.post("/{shift_id}/disable", response_model=ShiftOut)
async def disable_shift(shift_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    sh.status = ShiftDefStatus.disabled
    await db.commit()
    await db.refresh(sh)
    return sh


@router.post("/{shift_id}/enable", response_model=ShiftOut)
async def enable_shift(shift_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    sh.status = ShiftDefStatus.active
    await db.commit()
    await db.refresh(sh)
    return sh


@router.delete("/{shift_id}", status_code=204)
async def delete_shift(shift_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    tpl_count = await db.scalar(
        select(func.count()).select_from(CycleTemplateSlot).where(CycleTemplateSlot.shift_def_id == shift_id)
    ) or 0
    duty_count = await db.scalar(
        select(func.count()).select_from(DutyShift).where(DutyShift.shift_def_id == shift_id)
    ) or 0
    if tpl_count or duty_count:
        raise conflict(f"该班次已被 {tpl_count} 个模板槽位、{duty_count} 条排班记录引用，无法删除；可改为停用")
    await db.delete(sh)
    await db.commit()
    return Response(status_code=204)
