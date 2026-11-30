from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError, not_found
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import DutyShift, Person
from app.models.enums import DutyStatus, Role
from app.schemas.roster import ConflictResolveIn, RosterItemOut
from app.services.resort import resort_roster
from app.services.roster import expand_roster

router = APIRouter(prefix="/roster", tags=["roster"])


@router.get("", response_model=list[RosterItemOut])
async def get_roster(
    date_from: date = Query(),
    date_to: date = Query(),
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    rid = resolve_room(actor, room_id)
    stmt = select(DutyShift).where(DutyShift.duty_date.between(date_from, date_to))
    if rid is not None:
        stmt = stmt.where(DutyShift.room_id == rid)
    rows = (await db.execute(stmt.order_by(DutyShift.duty_date, DutyShift.shift_def_id, DutyShift.slot_index))).scalars().all()
    return rows


@router.post("/extend")
async def extend(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    rid = resolve_room(actor, room_id)
    if rid is None:
        raise AppError("room_required", "需指定机房", 400)
    today = date.today()
    created = await expand_roster(db, rid, today, today + timedelta(days=90))
    await db.commit()
    return {"created": created}


@router.get("/conflicts", response_model=list[RosterItemOut])
async def list_conflicts(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    rid = resolve_room(actor, room_id)
    stmt = select(DutyShift).where(DutyShift.status == DutyStatus.conflict)
    if rid is not None:
        stmt = stmt.where(DutyShift.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("/conflicts/{duty_shift_id}/resolve", response_model=RosterItemOut)
async def resolve_conflict(duty_shift_id: int, body: ConflictResolveIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    if actor.role != Role.director:
        raise AppError("forbidden", "仅主任可处理冲突", 403)
    ds = await db.get(DutyShift, duty_shift_id)
    if not ds:
        raise not_found("排班不存在")
    if body.action == "keep":
        ds.status = DutyStatus.scheduled
        ds.conflict_reason = None
    elif body.action == "apply":
        ds.status = DutyStatus.scheduled
        ds.conflict_reason = None
        await resort_roster(db, ds.room_id, ds.duty_date, days=1)
    else:
        raise AppError("bad_action", "不支持的操作", 400)
    await db.commit()
    await db.refresh(ds)
    return ds
