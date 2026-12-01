from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.core.scope import resolve_room, resolve_room_or_first
from app.db.session import get_session
from app.models import DutyLog, DutyShift, Person
from app.schemas.duty_log import DutyLogIn, DutyLogOut, DutyLogPatchIn
from app.services.duty_log import is_editable, safe_days, update_log, upsert_log

router = APIRouter(prefix="/duty-logs", tags=["duty-logs"])


async def _to_out(db: AsyncSession, log: DutyLog) -> DutyLogOut:
    ds = await db.get(DutyShift, log.duty_shift_id)
    author = await db.get(Person, log.author_id)
    return DutyLogOut(
        id=log.id, duty_shift_id=log.duty_shift_id, duty_date=ds.duty_date, shift_name=ds.shift_name,
        author_id=log.author_id, author_name=author.name if author else None,
        conclusion=log.conclusion.value, equipment_status=log.equipment_status,
        issues_handling=log.issues_handling, handover=log.handover, remark=log.remark,
        has_broadcast_incident=log.has_broadcast_incident, editable=is_editable(ds),
    )


@router.get("/safe-days")
async def get_safe_days(room_id: int | None = None, db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> dict:
    rid = await resolve_room_or_first(db, actor, room_id)
    if rid is None:
        return {"room_id": None, "safe_days": 0}
    return {"room_id": rid, "safe_days": await safe_days(db, rid)}


@router.get("", response_model=list[DutyLogOut])
async def list_logs(room_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
                    db: AsyncSession = Depends(get_session),
                    actor: Person = Depends(get_current_person)) -> list[DutyLogOut]:
    rid = await resolve_room_or_first(db, actor, room_id)
    stmt = select(DutyLog).join(DutyShift, DutyShift.id == DutyLog.duty_shift_id)
    if rid is not None:
        stmt = stmt.where(DutyLog.room_id == rid)
    if date_from is not None:
        stmt = stmt.where(DutyShift.duty_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(DutyShift.duty_date <= date_to)
    rows = (await db.execute(stmt.order_by(DutyShift.duty_date.desc(), DutyShift.start_time))).scalars().all()
    return [await _to_out(db, log) for log in rows]


@router.post("", response_model=DutyLogOut, status_code=201)
async def create_log(body: DutyLogIn, db: AsyncSession = Depends(get_session),
                     actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await upsert_log(db, actor, body)
    await db.commit()
    await db.refresh(log)
    return await _to_out(db, log)


@router.get("/{log_id}", response_model=DutyLogOut)
async def get_log(log_id: int, db: AsyncSession = Depends(get_session),
                  actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await db.get(DutyLog, log_id)
    if log is None:
        raise not_found("日志不存在")
    resolve_room(actor, log.room_id)
    return await _to_out(db, log)


@router.patch("/{log_id}", response_model=DutyLogOut)
async def patch_log(log_id: int, body: DutyLogPatchIn, db: AsyncSession = Depends(get_session),
                    actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await update_log(db, actor, log_id, body)
    await db.commit()
    await db.refresh(log)
    return await _to_out(db, log)
