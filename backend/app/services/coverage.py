from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    Coverage, DutyShift, Holiday, LeaveRequest, LeaveRequestItem, Person,
)
from app.models.enums import CoverageStatus, DutyMark, DutyStatus, LeaveStatus, PersonStatus, Role
from app.services.leave import (
    leave_progress, log_event, notify, room_director_ids, shift_started,
)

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
    holiday = (await db.execute(select(Holiday).where(
        Holiday.holiday_date == target.duty_date, Holiday.type == "holiday"))).scalar_one_or_none()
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


async def _finalize_if_done(db: AsyncSession, leave: LeaveRequest, approved_by: int | None = None) -> bool:
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    all_covered = bool(items)
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds is None or ds.status != DutyStatus.covered:
            all_covered = False
            break
    if all_covered:
        leave.status = LeaveStatus.approved
        leave.approved_at = datetime.now(timezone.utc)
        if approved_by is not None:
            leave.approved_by = approved_by
    return all_covered


async def _land(db: AsyncSession, cov: Coverage, ds: DutyShift, leave: LeaveRequest) -> bool:
    cov.status = CoverageStatus.effective
    cov.confirmed_at = datetime.now(timezone.utc)
    ds.actual_person_id = cov.assignee_id
    ds.status = DutyStatus.covered
    ds.mark = DutyMark.cover
    ds.coverage_id = cov.id
    return await _finalize_if_done(db, leave, approved_by=cov.assigned_by)


async def _validated_assignee(db: AsyncSession, leave: LeaveRequest, assignee_id: int) -> Person:
    person = await db.get(Person, assignee_id)
    if (person is None or person.room_id != leave.room_id
            or person.status != PersonStatus.active or person.role == Role.operator
            or person.id == leave.person_id):
        raise AppError("invalid_assignee", "顶班人必须是本机房在职非值机人员", 400)
    return person


async def assign_one(db: AsyncSession, leave: LeaveRequest, ds: DutyShift, assignee_id: int,
                     actor: Person, forced: bool = False) -> Coverage:
    if leave.status not in (LeaveStatus.pending, LeaveStatus.awaiting_coverage):
        raise AppError("bad_state", "当前请假状态不可指派顶班", 409)
    belongs = (await db.execute(
        select(LeaveRequestItem).where(
            LeaveRequestItem.leave_request_id == leave.id,
            LeaveRequestItem.duty_shift_id == ds.id,
        )
    )).scalar_one_or_none()
    if belongs is None:
        raise AppError("not_in_leave", "该班次不属于此请假单", 400)
    assignee = await _validated_assignee(db, leave, assignee_id)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可指派顶班", 409)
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

    history = (await db.execute(
        select(Coverage).where(
            Coverage.duty_shift_id == ds.id,
            Coverage.status.in_((CoverageStatus.rejected, CoverageStatus.revoked)),
        ).order_by(Coverage.id.desc())
    )).scalars().first()
    if history is not None:
        cov = history
        cov.leave_request_id = leave.id
        cov.assignee_id = assignee_id
        cov.assigned_by = actor.id
        cov.forced = forced
        cov.confirmed_at = None
        cov.status = CoverageStatus.pending
    else:
        cov = Coverage(leave_request_id=leave.id, duty_shift_id=ds.id, assignee_id=assignee_id,
                       assigned_by=actor.id, forced=forced)
        db.add(cov)
        await db.flush()

    ds.status = DutyStatus.leave_pending
    ds.leave_request_id = leave.id
    leave.status = LeaveStatus.awaiting_coverage

    name = assignee.name
    log_event(db, leave.id, "assign", actor.id, f"{ds.duty_date} {ds.shift_name} 指派 {name}")
    if forced:
        await _land(db, cov, ds, leave)
        log_event(db, leave.id, "force", actor.id, f"{ds.duty_date} {ds.shift_name} 强制 {name} 顶班")
        await notify(db, assignee_id, "coverage_forced", "顶班已强制生效",
                     f"{ds.duty_date} {ds.shift_name} 已由主任强制指派你顶班", "coverage", cov.id)
    else:
        await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                     f"{ds.duty_date} {ds.shift_name}"
                     f"（{ds.start_time.strftime('%H:%M')}-{ds.end_time.strftime('%H:%M')}）需要你顶班，请确认",
                     "coverage", cov.id)
    await db.flush()
    return cov


async def confirm(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可确认", 409)
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可确认", 403)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可确认", 409)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可确认", 409)
    was_approved = leave.status == LeaveStatus.approved
    approved_now = await _land(db, cov, ds, leave)
    log_event(db, leave.id, "confirm", actor.id,
              f"{ds.duty_date} {ds.shift_name} {actor.name} 确认顶班")
    applicant = await db.get(Person, leave.person_id)
    applicant_name = applicant.name if applicant else ""
    if approved_now and not was_approved:
        log_event(db, leave.id, "approved", cov.assigned_by, "全部班次已顶班")
        await notify(db, leave.person_id, "leave_approved", "请假已通过",
                     f"你的请假（{leave.date_from} 至 {leave.date_to}）已全部顶班，审批通过",
                     "leave", leave.id)
    else:
        covered, total = await leave_progress(db, leave)
        await notify(db, leave.person_id, "leave_progress", "顶班进度更新",
                     f"{ds.duty_date} {ds.shift_name} 已由 {actor.name} 顶班，"
                     f"还剩 {total - covered} 个班次待指派", "leave", leave.id)
    for did in await room_director_ids(db, ds.room_id):
        await notify(db, did, "coverage_confirmed", "顶班已确认",
                     f"{applicant_name} 的 {ds.duty_date} {ds.shift_name} 已由 {actor.name} 确认顶班",
                     "leave", leave.id)
    await db.flush()


async def reject(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可拒绝", 403)
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可拒绝", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可拒绝顶班", 409)
    cov.status = CoverageStatus.rejected
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    log_event(db, leave.id, "coverage_reject", actor.id,
              f"{ds.duty_date} {ds.shift_name} {actor.name} 拒绝顶班")
    for did in await room_director_ids(db, ds.room_id):
        await notify(db, did, "coverage_rejected", "顶班被拒绝",
                     f"{ds.duty_date} {ds.shift_name} 顶班被 {actor.name} 拒绝，请在详情页改派",
                     "leave", leave.id)
    await db.flush()


async def reassign(db: AsyncSession, cov: Coverage, assignee_id: int, actor: Person) -> None:
    if cov.status not in (CoverageStatus.pending, CoverageStatus.rejected,
                          CoverageStatus.revoked, CoverageStatus.effective):
        raise AppError("bad_state", "当前状态不可改派", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave is None:
        raise AppError("not_found", "请假单不存在", 404)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可改派", 409)
    if leave.status not in (LeaveStatus.pending, LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        raise AppError("bad_state", "当前请假状态不可改派", 409)
    person = await _validated_assignee(db, leave, assignee_id)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可改派", 409)
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)

    # 已生效顶班：先回退该班次与请假状态，再按新顶班人重新待确认
    was_effective = cov.status == CoverageStatus.effective
    old_assignee_id = cov.assignee_id
    if was_effective:
        if assignee_id == old_assignee_id:
            raise AppError("bad_assignee", "改派对象不能与原顶班人相同", 400)
        ds.actual_person_id = ds.original_person_id
        ds.status = DutyStatus.leave_pending
        ds.mark = DutyMark.none
        ds.coverage_id = None
        if leave.status == LeaveStatus.approved:
            leave.status = LeaveStatus.awaiting_coverage

    cov.assignee_id = assignee_id
    cov.assigned_by = actor.id
    cov.status = CoverageStatus.pending
    cov.forced = False
    cov.confirmed_at = None
    if was_effective:
        old = await db.get(Person, old_assignee_id)
        old_name = old.name if old else ""
        log_event(db, cov.leave_request_id, "reassign", actor.id,
                  f"{ds.duty_date} {ds.shift_name} 改派 {person.name}（原 {old_name}）")
        await notify(db, old_assignee_id, "coverage_revoked", "顶班已改派",
                     f"{ds.duty_date} {ds.shift_name} 顶班已改派给 {person.name}，无需你再顶班",
                     "coverage", cov.id)
    else:
        log_event(db, cov.leave_request_id, "reassign", actor.id,
                  f"{ds.duty_date} {ds.shift_name} 改派 {person.name}")
    await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                 f"{ds.duty_date} {ds.shift_name}"
                 f"（{ds.start_time.strftime('%H:%M')}-{ds.end_time.strftime('%H:%M')}）需要你顶班，请确认",
                 "coverage", cov.id)
    await db.flush()


async def force(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "仅待确认任务可强制生效", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可强制生效", 409)
    if await has_time_conflict(db, cov.assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段冲突，不可强制", 409)
    cov.forced = True
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可强制生效", 409)
    was_approved = leave.status == LeaveStatus.approved
    approved_now = await _land(db, cov, ds, leave)
    log_event(db, cov.leave_request_id, "force", actor.id,
              f"{ds.duty_date} {ds.shift_name} 强制生效")
    await notify(db, cov.assignee_id, "coverage_forced", "顶班已强制生效",
                 f"{ds.duty_date} {ds.shift_name} 顶班已被主任强制生效", "coverage", cov.id)
    if approved_now and not was_approved:
        log_event(db, leave.id, "approved", cov.assigned_by, "全部班次已顶班")
        await notify(db, leave.person_id, "leave_approved", "请假已通过",
                     f"你的请假（{leave.date_from} 至 {leave.date_to}）已全部顶班，审批通过",
                     "leave", leave.id)
    await db.flush()


async def revoke(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.effective:
        raise AppError("bad_state", "仅已生效顶班可撤销", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可撤销", 409)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可撤销顶班", 409)
    cov.status = CoverageStatus.revoked
    ds.actual_person_id = ds.original_person_id
    ds.status = DutyStatus.leave_pending
    ds.mark = DutyMark.none
    ds.coverage_id = None
    if leave.status == LeaveStatus.approved:
        leave.status = LeaveStatus.awaiting_coverage
    log_event(db, cov.leave_request_id, "revoke", actor.id,
              f"{ds.duty_date} {ds.shift_name} 撤销顶班")
    await notify(db, cov.assignee_id, "coverage_revoked", "顶班已撤销",
                 f"{ds.duty_date} {ds.shift_name} 顶班已撤销", "coverage", cov.id)
    await notify(db, leave.person_id, "coverage_revoked", "顶班已撤销",
                 f"{ds.duty_date} {ds.shift_name} 的顶班已撤销，等待主任重新指派", "leave", leave.id)
    await db.flush()


async def coverage_dtos(db: AsyncSession, covs: list[Coverage]) -> list[dict]:
    if not covs:
        return []
    shift_ids = {c.duty_shift_id for c in covs}
    shifts = {
        s.id: s for s in (await db.execute(
            select(DutyShift).where(DutyShift.id.in_(shift_ids))
        )).scalars().all()
    }
    leave_ids = {c.leave_request_id for c in covs}
    leaves = {
        lv.id: lv for lv in (await db.execute(
            select(LeaveRequest).where(LeaveRequest.id.in_(leave_ids))
        )).scalars().all()
    }
    person_ids = {lv.person_id for lv in leaves.values()}
    names = dict((await db.execute(
        select(Person.id, Person.name).where(Person.id.in_(person_ids))
    )).all()) if person_ids else {}
    out: list[dict] = []
    for c in covs:
        ds = shifts.get(c.duty_shift_id)
        lv = leaves.get(c.leave_request_id)
        out.append({
            "id": c.id, "leave_request_id": c.leave_request_id,
            "duty_shift_id": c.duty_shift_id, "assignee_id": c.assignee_id,
            "assigned_by": c.assigned_by, "forced": c.forced,
            "status": c.status.value if c.status else "",
            "confirmed_at": c.confirmed_at,
            "duty_date": ds.duty_date if ds else None,
            "shift_name": ds.shift_name if ds else "",
            "start_time": ds.start_time.strftime("%H:%M") if ds else "",
            "end_time": ds.end_time.strftime("%H:%M") if ds else "",
            "leave_person_name": names.get(lv.person_id, "") if lv else "",
            "leave_type": lv.leave_type if lv else "",
        })
    return out
