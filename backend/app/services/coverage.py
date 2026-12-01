from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    Coverage, DutyShift, Holiday, LeaveRequest, LeaveRequestItem, Person,
)
from app.models.enums import CoverageStatus, DutyMark, DutyStatus, LeaveStatus, PersonStatus, Role
from app.services.leave import notify

_CROSS = ("operator",)


def _interval(ds: DutyShift) -> tuple[datetime, datetime]:
    start = datetime.combine(ds.duty_date, ds.start_time)
    end = datetime.combine(ds.duty_date, ds.end_time)
    if ds.end_time <= ds.start_time:
        end += timedelta(days=1)
    return start, end


def _overlaps(a: DutyShift, b: DutyShift) -> bool:
    a0, a1 = _interval(a)
    b0, b1 = _interval(b)
    return a0 < b1 and b0 < a1


async def has_time_conflict(db: AsyncSession, person_id: int, target: DutyShift) -> bool:
    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.actual_person_id == person_id,
            DutyShift.duty_date.between(target.duty_date - timedelta(days=1), target.duty_date + timedelta(days=1)),
        )
    )).scalars().all()
    return any(r.id != target.id and _overlaps(r, target) for r in rows)


async def shift_candidates(db: AsyncSession, target: DutyShift) -> list[dict]:
    persons = (await db.execute(
        select(Person).where(
            Person.room_id == target.room_id,
            Person.status == PersonStatus.active,
            Person.role != Role.operator,
        )
    )).scalars().all()
    holiday = (await db.execute(select(Holiday).where(Holiday.holiday_date == target.duty_date))).scalar_one_or_none()
    since = datetime.now(timezone.utc) - timedelta(days=30)
    out = []
    for p in persons:
        cnt = (await db.execute(
            select(func.count(Coverage.id)).where(
                Coverage.assignee_id == p.id, Coverage.status == CoverageStatus.effective,
                Coverage.created_at >= since,
            )
        )).scalar_one()
        out.append({
            "person_id": p.id, "name": p.name, "coverage_30d": cnt,
            "holiday": holiday is not None,
            "conflict": await has_time_conflict(db, p.id, target),
        })
    out.sort(key=lambda x: (x["conflict"], x["coverage_30d"]))
    return out


async def _finalize_if_done(db: AsyncSession, leave: LeaveRequest) -> None:
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    all_covered = True
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds.status != DutyStatus.covered:
            all_covered = False
            break
    if all_covered and items:
        leave.status = LeaveStatus.approved


async def assign_one(db: AsyncSession, leave: LeaveRequest, ds: DutyShift, assignee_id: int,
                     actor: Person, forced: bool = False) -> Coverage:
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)
    pending = (await db.execute(
        select(Coverage).where(
            Coverage.duty_shift_id == ds.id,
            Coverage.status.in_((CoverageStatus.pending, CoverageStatus.effective)),
        )
    )).scalar_one_or_none()
    if pending:
        raise AppError("already_assigned", "该班次已有顶班任务", 409)
    cov = Coverage(leave_request_id=leave.id, duty_shift_id=ds.id, assignee_id=assignee_id,
                   assigned_by=actor.id, forced=forced)
    db.add(cov)
    await db.flush()
    ds.status = DutyStatus.leave_pending
    ds.leave_request_id = leave.id
    leave.status = LeaveStatus.awaiting_coverage
    if forced:
        await _land(db, cov, ds, leave)
    else:
        await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                     f"你被指派顶班（班次 #{ds.id}），请确认", "coverage", cov.id)
    await db.flush()
    return cov


async def _land(db: AsyncSession, cov: Coverage, ds: DutyShift, leave: LeaveRequest) -> None:
    cov.status = CoverageStatus.effective
    cov.confirmed_at = datetime.now(timezone.utc)
    ds.actual_person_id = cov.assignee_id
    ds.status = DutyStatus.covered
    ds.mark = DutyMark.cover
    ds.coverage_id = cov.id
    await _finalize_if_done(db, leave)


async def confirm(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可确认", 409)
    if cov.assignee_id != actor.id and not cov.forced:
        raise AppError("forbidden", "仅被指派人可确认", 403)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    await _land(db, cov, ds, leave)
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == ds.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "coverage_confirmed", "顶班已确认", f"班次 #{ds.id} 顶班已生效", "coverage", cov.id)
    if leave.status == LeaveStatus.approved:
        await notify(db, leave.person_id, "leave_approved", "请假已通过",
                     f"你的请假（{leave.date_from} 至 {leave.date_to}）已由 {actor.name} 顶班，审批通过", "leave", leave.id)
    else:
        await notify(db, leave.person_id, "coverage_confirmed", "顶班已确认",
                     f"班次 #{ds.id} 已由 {actor.name} 确认顶班", "coverage", cov.id)
    await db.flush()


async def reject(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可拒绝", 403)
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可拒绝", 409)
    cov.status = CoverageStatus.rejected
    ds = await db.get(DutyShift, cov.duty_shift_id)
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == ds.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "coverage_rejected", "顶班被拒绝", f"班次 #{ds.id} 顶班被拒绝，请改派", "coverage", cov.id)
    await db.flush()


async def reassign(db: AsyncSession, cov: Coverage, assignee_id: int, actor: Person) -> None:
    if cov.status not in (CoverageStatus.pending, CoverageStatus.rejected):
        raise AppError("bad_state", "当前状态不可改派", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)
    cov.assignee_id = assignee_id
    cov.status = CoverageStatus.pending
    cov.forced = False
    await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                 f"你被指派顶班（班次 #{ds.id}），请确认", "coverage", cov.id)
    await db.flush()


async def force(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "仅待确认任务可强制生效", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if await has_time_conflict(db, cov.assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段冲突，不可强制", 409)
    cov.forced = True
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    await _land(db, cov, ds, leave)
    await notify(db, cov.assignee_id, "coverage_forced", "顶班已强制生效", f"班次 #{ds.id} 顶班已被主任强制生效", "coverage", cov.id)
    await db.flush()


async def revoke(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.effective:
        raise AppError("bad_state", "仅已生效顶班可撤销", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds.duty_date < date.today():
        raise AppError("started", "班次已开始，不可撤销", 409)
    cov.status = CoverageStatus.revoked
    ds.actual_person_id = ds.original_person_id
    ds.status = DutyStatus.leave_pending
    ds.mark = DutyMark.none
    ds.coverage_id = None
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave and leave.status == LeaveStatus.approved:
        leave.status = LeaveStatus.awaiting_coverage
    await notify(db, cov.assignee_id, "coverage_revoked", "顶班已撤销", f"班次 #{ds.id} 顶班已撤销", "coverage", cov.id)
    await db.flush()
