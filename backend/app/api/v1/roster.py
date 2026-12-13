from datetime import date, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError, not_found
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import DutyShift, LeaveRequest, LeaveRequestItem, Person
from app.models.enums import DutyStatus, LeaveStatus, Role
from app.schemas.roster import ConflictResolveIn, RosterItemOut
from app.services.resort import resort_roster
from app.services.roster import expand_roster
from app.services.roster_export import XLSX_MEDIA_TYPE, build_roster_workbook

router = APIRouter(prefix="/roster", tags=["roster"])


async def _leave_map(db: AsyncSession, rows: list[DutyShift]) -> dict[int, tuple[str, int]]:
    ids = [r.id for r in rows]
    if not ids:
        return {}
    triples = (await db.execute(
        select(LeaveRequestItem.duty_shift_id, LeaveRequest.status, LeaveRequest.id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(
            LeaveRequestItem.duty_shift_id.in_(ids),
            LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.awaiting_coverage,
                                     LeaveStatus.withdraw_pending, LeaveStatus.approved)),
        )
    )).all()
    prio = {"pending": 1, "awaiting_coverage": 2, "withdraw_pending": 3, "approved": 4}
    best: dict[int, tuple[str, int]] = {}
    for shift_id, status, leave_id in triples:
        current = best.get(shift_id)
        if current is None or prio[status.value] > prio[current[0]]:
            best[shift_id] = (status.value, leave_id)
    return best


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

    # Bulk query person names to avoid N+1
    act_ids = {r.actual_person_id for r in rows}
    org_ids = {r.original_person_id for r in rows if r.original_person_id}
    all_ids = act_ids | org_ids
    people_rows = (await db.execute(select(Person).where(Person.id.in_(all_ids)))).scalars().all()
    name_by_id = {p.id: p.name for p in people_rows}
    leave_map = await _leave_map(db, list(rows))

    return [
        RosterItemOut.model_validate({
            "id": ds.id,
            "duty_date": ds.duty_date,
            "shift_def_id": ds.shift_def_id,
            "slot_index": ds.slot_index,
            "shift_name": ds.shift_name,
            "start_time": ds.start_time,
            "end_time": ds.end_time,
            "required_count": ds.required_count,
            "color": ds.color,
            "original_person_id": ds.original_person_id,
            "actual_person_id": ds.actual_person_id,
            "status": ds.status,
            "mark": ds.mark,
            "leave_request_id": ds.leave_request_id,
            "coverage_id": ds.coverage_id,
            "conflict_reason": ds.conflict_reason,
            "leave_status": leave_map.get(ds.id, (None, None))[0],
            "leave_id": leave_map.get(ds.id, (None, None))[1],
            "person_name": name_by_id.get(ds.actual_person_id, ""),
            "original_person_name": name_by_id.get(ds.original_person_id),
        })
        for ds in rows
    ]


@router.get("/export")
async def export_roster(
    month: str = Query(),
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    try:
        month_start = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise AppError("bad_month", "月份格式应为 YYYY-MM", 400)
    rid = resolve_room(actor, room_id)
    if rid is None:
        raise AppError("room_required", "需指定机房", 400)
    content, filename = await build_roster_workbook(db, rid, month_start)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"roster.xlsx\"; "
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )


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
    rows = (await db.execute(stmt)).scalars().all()

    # Bulk query person names to avoid N+1
    act_ids = {r.actual_person_id for r in rows}
    org_ids = {r.original_person_id for r in rows if r.original_person_id}
    all_ids = act_ids | org_ids
    people_rows = (await db.execute(select(Person).where(Person.id.in_(all_ids)))).scalars().all()
    name_by_id = {p.id: p.name for p in people_rows}
    leave_map = await _leave_map(db, list(rows))

    return [
        RosterItemOut.model_validate({
            "id": ds.id,
            "duty_date": ds.duty_date,
            "shift_def_id": ds.shift_def_id,
            "slot_index": ds.slot_index,
            "shift_name": ds.shift_name,
            "start_time": ds.start_time,
            "end_time": ds.end_time,
            "required_count": ds.required_count,
            "color": ds.color,
            "original_person_id": ds.original_person_id,
            "actual_person_id": ds.actual_person_id,
            "status": ds.status,
            "mark": ds.mark,
            "leave_request_id": ds.leave_request_id,
            "coverage_id": ds.coverage_id,
            "conflict_reason": ds.conflict_reason,
            "leave_status": leave_map.get(ds.id, (None, None))[0],
            "leave_id": leave_map.get(ds.id, (None, None))[1],
            "person_name": name_by_id.get(ds.actual_person_id, ""),
            "original_person_name": name_by_id.get(ds.original_person_id),
        })
        for ds in rows
    ]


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
