from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    DutyShift, LeaveRequest, LeaveRequestItem, Person, SubstituteRequest, SwapItem, SwapRequest,
)
from app.models.enums import (
    DutyMark, DutyStatus, LeaveStatus, PersonStatus, Role, SubstituteStatus, SwapStatus,
)
from app.services.coverage import has_time_conflict
from app.services.leave import notify

TZ = ZoneInfo("Asia/Shanghai")


async def substitute_candidates(db: AsyncSession, requester: Person, shift_ids: list[int]) -> list[dict]:
    shifts = (await db.execute(select(DutyShift).where(
        DutyShift.id.in_(shift_ids), DutyShift.room_id == requester.room_id,
    ))).scalars().all()
    persons = (await db.execute(select(Person).where(
        Person.room_id == requester.room_id, Person.status == PersonStatus.active,
    ))).scalars().all()
    out = []
    for p in persons:
        conflict = False
        for ds in shifts:
            if await has_time_conflict(db, p.id, ds):
                conflict = True
                break
        out.append({"person_id": p.id, "name": p.name, "conflict": conflict})
    return out


async def create_substitute(db: AsyncSession, requester: Person, substitute_id: int, duty_shift_id: int) -> SubstituteRequest:
    if substitute_id == requester.id:
        raise AppError("self_substitute", "不可代班自己", 400)
    ds = await db.get(DutyShift, duty_shift_id)
    if not ds or ds.original_person_id != requester.id:
        raise AppError("not_yours", "只能对自己的班次发起代班", 403)
    now = datetime.now(TZ)
    end_dt = datetime.combine(ds.duty_date, ds.end_time or time.max, tzinfo=TZ)
    if ds.end_time and ds.start_time and ds.end_time <= ds.start_time:
        end_dt += timedelta(days=1)
    if now >= end_dt or ds.status != DutyStatus.scheduled \
            or ds.leave_request_id or ds.swap_request_id or ds.substitute_request_id:
        raise AppError("shift_unavailable", "班次不可代班（已结束或已占用）", 409)
    sub = await db.get(Person, substitute_id)
    if not sub or sub.room_id != requester.room_id or sub.status.value != "active":
        raise AppError("invalid_substitute", "代班人无效", 400)
    dup = (await db.execute(
        select(SubstituteRequest.id).where(
            SubstituteRequest.duty_shift_id == duty_shift_id,
            SubstituteRequest.status == SubstituteStatus.pending,
        )
    )).scalars().first()
    if dup is not None:
        raise AppError("duplicate_substitute", "该班次已有待确认的代班申请", 409)
    pending_swap = (await db.execute(
        select(SwapItem.id)
        .join(SwapRequest, SwapRequest.id == SwapItem.swap_request_id)
        .where(
            SwapRequest.status == SwapStatus.pending,
            (SwapItem.initiator_shift_id == duty_shift_id) | (SwapItem.target_shift_id == duty_shift_id),
        )
    )).scalars().first()
    if pending_swap is not None:
        raise AppError("shift_unavailable", "该班次已有待确认的换班申请", 409)
    pending_leave = (await db.execute(
        select(LeaveRequestItem.id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(
            LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.awaiting_coverage, LeaveStatus.approved)),
            LeaveRequestItem.duty_shift_id == duty_shift_id,
        )
    )).scalars().first()
    if pending_leave is not None:
        raise AppError("shift_unavailable", "该班次已有待审批/生效中的请假", 409)
    if await has_time_conflict(db, substitute_id, ds):
        raise AppError("time_conflict", "代班人该时段已有值班/顶班/请假", 409)
    req = SubstituteRequest(room_id=requester.room_id, requester_id=requester.id,
                            substitute_id=substitute_id, duty_shift_id=duty_shift_id)
    db.add(req)
    await db.flush()
    await notify(db, substitute_id, "substitute_pending", "代班待确认", f"{requester.name} 请你代班", "substitute", req.id)
    await db.flush()
    return req


async def confirm(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id != req.substitute_id:
        raise AppError("forbidden", "仅代班人可确认", 403)
    if req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "该代班不可确认", 409)
    ds = await db.get(DutyShift, req.duty_shift_id)
    ds.actual_person_id = req.substitute_id
    ds.mark = DutyMark.substitute
    ds.substitute_request_id = req.id
    req.status = SubstituteStatus.effective
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == req.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "substitute_effective", "代班知会", f"班次 #{ds.id} 由 {actor.name} 代班", "substitute", req.id)
    await notify(db, req.requester_id, "substitute_effective", "代班已生效",
                 f"{actor.name} 已确认代班（班次 #{ds.id}）", "substitute", req.id)
    await db.flush()


async def reject(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id != req.substitute_id or req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "不可拒绝", 409)
    req.status = SubstituteStatus.rejected
    await notify(db, req.requester_id, "substitute_rejected", "代班被拒绝", f"代班 #{req.id} 被拒绝", "substitute", req.id)
    await db.flush()


async def cancel(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id not in (req.requester_id, req.substitute_id) and actor.role != Role.director:
        raise AppError("forbidden", "无权取消", 403)
    if req.status == SubstituteStatus.effective:
        ds = await db.get(DutyShift, req.duty_shift_id)
        ds.actual_person_id = ds.original_person_id
        ds.mark = DutyMark.none
        ds.substitute_request_id = None
    elif req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "当前状态不可取消", 409)
    req.status = SubstituteStatus.cancelled
    await db.flush()
