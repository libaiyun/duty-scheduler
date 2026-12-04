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
