from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import (
    Coverage, DutyShift, LeaveEvent, LeaveRequest, LeaveRequestItem, Person,
)
from app.models.enums import LeaveStatus, Role
from app.schemas.leave import (
    LeaveCreateIn, LeaveDetailOut, LeaveEventOut, LeaveItemDetailOut, LeaveItemOut,
    LeaveOptionOut, LeaveOut, LeaveRejectIn,
)
from app.services.audit import write_audit
from app.services.leave import (
    create_leave, derive_status, leave_options, log_event, notify, rollback_unstarted,
    room_director_ids, shift_started,
)

router = APIRouter(prefix="/leaves", tags=["leaves"])
director = require_roles(Role.director)


async def _items_by_leave(db: AsyncSession, leave_ids: list[int]):
    if not leave_ids:
        return {}, {}
    rows = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id.in_(leave_ids))
    )).scalars().all()
    shift_ids = {r.duty_shift_id for r in rows}
    shifts = {
        ds.id: ds for ds in (await db.execute(
            select(DutyShift).where(DutyShift.id.in_(shift_ids))
        )).scalars().all()
    } if shift_ids else {}
    grouped: dict[int, list[LeaveRequestItem]] = {}
    for r in rows:
        grouped.setdefault(r.leave_request_id, []).append(r)
    return grouped, shifts


def _shift_key(shift_by_id: dict[int, DutyShift], row: LeaveRequestItem):
    ds = shift_by_id.get(row.duty_shift_id)
    if ds is None:
        return (date.max, datetime.min.time())
    return (ds.duty_date, ds.start_time)


async def _names(db: AsyncSession, person_ids: set[int]) -> dict[int, str]:
    if not person_ids:
        return {}
    return dict((await db.execute(
        select(Person.id, Person.name).where(Person.id.in_(person_ids))
    )).all())


async def _to_out_many(db: AsyncSession, leaves: list[LeaveRequest]) -> list[LeaveOut]:
    grouped, shift_by_id = await _items_by_leave(db, [lv.id for lv in leaves])
    names = await _names(db, {lv.person_id for lv in leaves})
    out: list[LeaveOut] = []
    for lv in leaves:
        items = []
        covered = 0
        for row in sorted(grouped.get(lv.id, []), key=lambda r: _shift_key(shift_by_id, r)):
            ds = shift_by_id.get(row.duty_shift_id)
            if ds is None:
                continue
            if ds.status.value == "covered":
                covered += 1
            items.append(LeaveItemOut(duty_shift_id=ds.id, duty_date=ds.duty_date,
                                      shift_name=ds.shift_name))
        out.append(LeaveOut(
            id=lv.id, person_id=lv.person_id, person_name=names.get(lv.person_id, ""),
            leave_type=lv.leave_type, reason=lv.reason,
            date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value,
            reject_reason=lv.reject_reason, total_shifts=len(items),
            covered_shifts=covered, created_at=lv.created_at, items=items,
        ))
    return out


@router.get("/options")
async def options(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
                  db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    available, skipped = await leave_options(db, person, date_from, date_to)
    return {
        "available": [LeaveOptionOut(**a) for a in available],
        "skipped": [LeaveOptionOut(**s) for s in skipped],
    }


@router.post("", response_model=LeaveOut, status_code=201)
async def create(body: LeaveCreateIn, db: AsyncSession = Depends(get_session),
                 person: Person = Depends(get_current_person)):
    if person.role != Role.operator:
        raise AppError("forbidden", "仅值机员可发起请假", 403)
    lv = await create_leave(db, person, body.leave_type, body.reason,
                            body.shift_ids, body.date_from, body.date_to)
    log_event(db, lv.id, "submit", person.id)
    for did in await room_director_ids(db, lv.room_id):
        await notify(db, did, "leave_submitted", "新的请假申请",
                     f"{person.name} 提交了 {lv.date_from} 至 {lv.date_to} 的请假，请审批",
                     "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.get("", response_model=list[LeaveOut])
async def list_mine(status: str | None = None,
                    db: AsyncSession = Depends(get_session),
                    person: Person = Depends(get_current_person)):
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc())
    if person.role != Role.admin:
        stmt = stmt.where(LeaveRequest.room_id == person.room_id)
    if person.role == Role.operator:
        stmt = stmt.where(LeaveRequest.person_id == person.id)
    if status:
        wanted = []
        for raw in status.split(","):
            raw = raw.strip()
            if not raw:
                continue
            try:
                wanted.append(LeaveStatus(raw))
            except ValueError:
                raise AppError("bad_status", f"未知状态：{raw}", 400)
        if wanted:
            stmt = stmt.where(LeaveRequest.status.in_(wanted))
    rows = (await db.execute(stmt)).scalars().all()
    return await _to_out_many(db, list(rows))


@router.get("/{leave_id}", response_model=LeaveDetailOut)
async def detail(leave_id: int, db: AsyncSession = Depends(get_session),
                 person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if person.role == Role.operator and lv.person_id != person.id:
        raise AppError("forbidden", "无权查看他人请假", 403)
    if person.role == Role.director and lv.room_id != person.room_id:
        raise AppError("forbidden", "无权查看其他机房请假", 403)
    if person.role not in (Role.operator, Role.director, Role.admin):
        raise AppError("forbidden", "无权查看请假详情", 403)

    grouped, shift_by_id = await _items_by_leave(db, [lv.id])
    rows = sorted(grouped.get(lv.id, []), key=lambda r: _shift_key(shift_by_id, r))
    coverages = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == lv.id).order_by(Coverage.id)
    )).scalars().all()
    latest: dict[int, Coverage] = {}
    for c in coverages:
        latest[c.duty_shift_id] = c

    events = (await db.execute(
        select(LeaveEvent).where(LeaveEvent.leave_id == lv.id)
        .order_by(LeaveEvent.created_at, LeaveEvent.id)
    )).scalars().all()
    person_ids = {lv.person_id}
    person_ids.update(c.assignee_id for c in latest.values())
    person_ids.update(e.actor_id for e in events if e.actor_id)
    names = await _names(db, person_ids)

    items = []
    covered = 0
    for row in rows:
        ds = shift_by_id.get(row.duty_shift_id)
        if ds is None:
            continue
        cov = latest.get(ds.id)
        if ds.status.value == "covered":
            covered += 1
        items.append(LeaveItemDetailOut(
            duty_shift_id=ds.id, duty_date=ds.duty_date, shift_name=ds.shift_name,
            start_time=ds.start_time.strftime("%H:%M"), end_time=ds.end_time.strftime("%H:%M"),
            started=shift_started(ds),
            coverage_id=cov.id if cov else None,
            coverage_status=cov.status.value if cov else None,
            assignee_id=cov.assignee_id if cov else None,
            assignee_name=names.get(cov.assignee_id) if cov else None,
            forced=bool(cov.forced) if cov else False,
        ))

    return LeaveDetailOut(
        id=lv.id, person_id=lv.person_id, person_name=names.get(lv.person_id, ""),
        leave_type=lv.leave_type, reason=lv.reason,
        date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value,
        reject_reason=lv.reject_reason, approved_at=lv.approved_at, created_at=lv.created_at,
        total_shifts=len(items), covered_shifts=covered, items=items,
        events=[
            LeaveEventOut(id=e.id, type=e.type, actor_id=e.actor_id,
                          actor_name=names.get(e.actor_id) if e.actor_id else None,
                          note=e.note, created_at=e.created_at)
            for e in events
        ],
    )


@router.post("/{leave_id}/withdraw", response_model=LeaveOut)
async def withdraw(leave_id: int, db: AsyncSession = Depends(get_session),
                   person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中", 409)
    if lv.status == LeaveStatus.pending:
        lv.status = LeaveStatus.withdrawn
        log_event(db, lv.id, "withdraw", person.id)
        for did in await room_director_ids(db, lv.room_id):
            await notify(db, did, "leave_withdraw", "请假已撤回",
                         f"{person.name} 撤回了 {lv.date_from} 至 {lv.date_to} 的请假",
                         "leave", lv.id)
    elif lv.status in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        lv.status = LeaveStatus.withdraw_pending
        log_event(db, lv.id, "withdraw_request", person.id)
        for did in await room_director_ids(db, lv.room_id):
            await notify(db, did, "leave_withdraw_request", "请假撤回申请",
                         f"{person.name} 申请撤回 {lv.date_from} 至 {lv.date_to} 的请假，请处理",
                         "leave", lv.id)
    else:
        raise AppError("bad_state", "当前状态不可撤回", 409)
    write_audit(db, person.id, "leave.withdraw", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/agree", response_model=LeaveOut)
async def withdraw_agree(leave_id: int, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    skipped = await rollback_unstarted(db, lv, "请假已撤回")
    lv.status = LeaveStatus.withdrawn
    note = "主任同意撤回" + (f"；未回退：{'、'.join(skipped)}" if skipped else "")
    log_event(db, lv.id, "withdraw_agree", actor.id, note)
    if skipped:
        content = (f"你的请假（{lv.date_from} 至 {lv.date_to}）已撤回，未开始班次已恢复；"
                   f"{len(skipped)} 个已开始班次未回退")
    else:
        content = f"你的请假（{lv.date_from} 至 {lv.date_to}）已撤回，未开始班次已恢复"
    await notify(db, lv.person_id, "leave_withdraw_agreed", "撤回已通过", content, "leave", lv.id)
    write_audit(db, actor.id, "leave.withdraw_agree", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/reject", response_model=LeaveOut)
async def withdraw_reject(leave_id: int, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    lv.status = await derive_status(db, lv)
    log_event(db, lv.id, "withdraw_reject", actor.id)
    await notify(db, lv.person_id, "leave_withdraw_rejected", "撤回被拒绝",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）撤回申请被拒绝，请假继续有效",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.withdraw_reject", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/cancel", response_model=LeaveOut)
async def withdraw_cancel(leave_id: int, db: AsyncSession = Depends(get_session),
                          person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    lv.status = await derive_status(db, lv)
    log_event(db, lv.id, "withdraw_cancel", person.id)
    write_audit(db, person.id, "leave.withdraw_cancel", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/reject", response_model=LeaveOut)
async def reject(leave_id: int, body: LeaveRejectIn,
                 db: AsyncSession = Depends(get_session),
                 actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    reason = body.reason.strip()
    if not reason or len(reason) > 200:
        raise AppError("bad_reason", "驳回原因需 1-200 字", 400)
    if lv.status != LeaveStatus.pending:
        raise AppError("bad_state", "仅待审批单可驳回", 409)
    lv.status = LeaveStatus.rejected
    lv.reject_reason = reason
    lv.approved_by = actor.id
    log_event(db, lv.id, "reject", actor.id, reason)
    await notify(db, lv.person_id, "leave_rejected", "请假被驳回",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）被驳回：{reason}",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.reject", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/void", response_model=LeaveOut)
async def void(leave_id: int, db: AsyncSession = Depends(get_session),
               actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status not in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        raise AppError("bad_state", "仅顶班待确认/已生效可作废", 409)
    skipped = await rollback_unstarted(db, lv, "请假已作废")
    lv.status = LeaveStatus.voided
    note = "主任作废" + (f"；未回退：{'、'.join(skipped)}" if skipped else "")
    log_event(db, lv.id, "void", actor.id, note)
    if skipped:
        content = (f"你的请假（{lv.date_from} 至 {lv.date_to}）已被主任作废，未开始班次已恢复；"
                   f"{len(skipped)} 个已开始班次未回退")
    else:
        content = f"你的请假（{lv.date_from} 至 {lv.date_to}）已被主任作废，未开始班次已恢复"
    await notify(db, lv.person_id, "leave_voided", "请假已作废", content, "leave", lv.id)
    write_audit(db, actor.id, "leave.void", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]
