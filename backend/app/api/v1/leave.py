from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import LeaveRequest, LeaveRequestItem, Person
from app.models.enums import LeaveStatus, Role
from app.schemas.leave import LeaveCreateIn, LeaveItemOut, LeaveOptionOut, LeaveOut
from app.services.audit import write_audit
from app.services.leave import create_leave, leave_options, rollback_unstarted

router = APIRouter(prefix="/leaves", tags=["leaves"])
director = require_roles(Role.director, Role.admin)


async def _to_out(db: AsyncSession, lv: LeaveRequest) -> LeaveOut:
    rows = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == lv.id)
    )).scalars().all()
    from app.models import DutyShift
    items = []
    for r in rows:
        ds = await db.get(DutyShift, r.duty_shift_id)
        items.append(LeaveItemOut(duty_shift_id=r.duty_shift_id, duty_date=ds.duty_date, shift_name=ds.shift_name))
    return LeaveOut(id=lv.id, person_id=lv.person_id, leave_type=lv.leave_type, reason=lv.reason,
                    date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value, items=items)


@router.get("/options")
async def options(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
                  db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    available, skipped = await leave_options(db, person, date_from, date_to)
    return {
        "available": [LeaveOptionOut(**a) for a in available],
        "skipped": [LeaveOptionOut(**s) for s in skipped],
    }


@router.post("", response_model=LeaveOut, status_code=201)
async def create(body: LeaveCreateIn, db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    if person.role != Role.operator:
        raise AppError("forbidden", "仅值机员可发起请假", 403)
    lv = await create_leave(db, person, body.leave_type, body.reason, body.shift_ids, body.date_from, body.date_to)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.get("", response_model=list[LeaveOut])
async def list_mine(db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc())
    if person.role != Role.admin:
        stmt = stmt.where(LeaveRequest.room_id == person.room_id)
    if person.role == Role.operator:
        stmt = stmt.where(LeaveRequest.person_id == person.id)
    rows = (await db.execute(stmt)).scalars().all()
    return [await _to_out(db, lv) for lv in rows]


@router.post("/{leave_id}/withdraw", response_model=LeaveOut)
async def withdraw(leave_id: int, db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status == LeaveStatus.pending:
        lv.status = LeaveStatus.withdrawn
    elif lv.status in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        from app.services.leave import notify
        from app.models import Person as _P
        directors = (await db.execute(
            select(_P.id).where(_P.room_id == lv.room_id, _P.role == Role.director)
        )).scalars().all()
        for did in directors:
            await notify(db, did, "leave_withdraw_request", "请假撤回申请", f"{person.name} 申请撤回请假单 #{lv.id}", "leave", lv.id)
    else:
        raise AppError("bad_state", "当前状态不可撤回", 409)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.post("/{leave_id}/reject", response_model=LeaveOut)
async def reject(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if actor.role != Role.admin and lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.pending:
        raise AppError("bad_state", "仅待审批单可驳回", 409)
    lv.status = LeaveStatus.rejected
    lv.approved_by = actor.id
    write_audit(db, actor.id, "leave.reject", lv.room_id, "leave", lv.id)
    from app.services.leave import notify
    await notify(db, lv.person_id, "leave_rejected", "请假被驳回", f"你的请假单 #{lv.id} 已被驳回", "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.post("/{leave_id}/void", response_model=LeaveOut)
async def void(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if actor.role != Role.admin and lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status not in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        raise AppError("bad_state", "仅顶班待确认/已生效可作废", 409)
    await rollback_unstarted(db, lv)
    lv.status = LeaveStatus.voided
    write_audit(db, actor.id, "leave.void", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)
