from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    Coverage, DutyShift, LeaveEvent, LeaveRequest, LeaveRequestItem, Message, Person,
    SubstituteRequest, SwapItem, SwapRequest,
)
from app.models.enums import (
    CoverageStatus, DutyMark, DutyStatus, LeaveStatus, Role, SubstituteStatus, SwapStatus,
)

ACTIVE_LEAVE = (LeaveStatus.pending, LeaveStatus.awaiting_coverage, LeaveStatus.approved)
TZ = ZoneInfo("Asia/Shanghai")


def shift_started(ds: DutyShift) -> bool:
    now = datetime.now(TZ)
    start = datetime.combine(ds.duty_date, ds.start_time, tzinfo=TZ)
    return now >= start


async def _blocked_shift_ids(db: AsyncSession, person_id: int) -> set[int]:
    stmt = (
        select(LeaveRequestItem.duty_shift_id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(LeaveRequest.person_id == person_id, LeaveRequest.status.in_(ACTIVE_LEAVE))
    )
    return set((await db.execute(stmt)).scalars().all())


async def _pending_change_shift_ids(db: AsyncSession) -> set[int]:
    ids = set((await db.execute(
        select(SubstituteRequest.duty_shift_id).where(SubstituteRequest.status == SubstituteStatus.pending)
    )).scalars().all())
    rows = (await db.execute(
        select(SwapItem.initiator_shift_id, SwapItem.target_shift_id)
        .join(SwapRequest, SwapRequest.id == SwapItem.swap_request_id)
        .where(SwapRequest.status == SwapStatus.pending)
    )).all()
    for a, b in rows:
        ids.add(a)
        ids.add(b)
    return ids


def _skip_reason(ds: DutyShift, blocked: set[int], pending_changes: set[int]) -> str | None:
    if shift_started(ds):
        return "已开始或已结束"
    if ds.id in pending_changes:
        return "已有待确认的换班/代班"
    if ds.status != DutyStatus.scheduled:
        return "已有生效中变更或请假"
    if ds.leave_request_id or ds.id in blocked:
        return "已存在请假"
    if ds.swap_request_id or ds.substitute_request_id:
        return "已有生效中变更"
    return None


def log_event(db: AsyncSession, leave_id: int, type_: str,
              actor_id: int | None = None, note: str | None = None) -> None:
    if note is not None and len(note) > 200:
        note = note[:200]
    db.add(LeaveEvent(leave_id=leave_id, type=type_, actor_id=actor_id, note=note))


async def room_director_ids(db: AsyncSession, room_id: int) -> list[int]:
    rows = (await db.execute(
        select(Person.id).where(Person.room_id == room_id, Person.role == Role.director)
    )).scalars().all()
    return list(rows)


async def leave_progress(db: AsyncSession, leave: LeaveRequest) -> tuple[int, int]:
    """返回 (已覆盖班次数, 总班次数)。"""
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    covered = 0
    for item in items:
        ds = await db.get(DutyShift, item.duty_shift_id)
        if ds is not None and ds.status == DutyStatus.covered:
            covered += 1
    return covered, len(items)


async def derive_status(db: AsyncSession, leave: LeaveRequest) -> LeaveStatus:
    """撤回被拒绝/本人撤销时，恢复状态由数据推导。"""
    covered, total = await leave_progress(db, leave)
    if total and covered == total:
        return LeaveStatus.approved
    return LeaveStatus.awaiting_coverage


async def leave_options(db: AsyncSession, person: Person, date_from: date, date_to: date):
    blocked = await _blocked_shift_ids(db, person.id)
    pending_changes = await _pending_change_shift_ids(db)
    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.original_person_id == person.id,
            DutyShift.duty_date.between(date_from, date_to),
        ).order_by(DutyShift.duty_date, DutyShift.start_time)
    )).scalars().all()
    available, skipped = [], []
    for ds in rows:
        reason = _skip_reason(ds, blocked, pending_changes)
        item = {"duty_shift_id": ds.id, "duty_date": ds.duty_date, "shift_name": ds.shift_name,
                "start_time": ds.start_time.strftime("%H:%M"), "end_time": ds.end_time.strftime("%H:%M")}
        if reason:
            skipped.append({**item, "reason": reason})
        else:
            available.append({**item, "reason": None})
    return available, skipped


async def create_leave(db: AsyncSession, person: Person, leave_type: str, reason: str,
                       shift_ids: list[int] | None, date_from: date | None, date_to: date | None) -> LeaveRequest:
    blocked = await _blocked_shift_ids(db, person.id)
    pending_changes = await _pending_change_shift_ids(db)

    if shift_ids is None:
        if date_from is None or date_to is None:
            raise AppError("range_required", "请提供班次或日期范围", 400)
        if date_to < date_from:
            raise AppError("bad_range", "结束日期不能早于开始日期", 400)
        if (date_to - date_from).days > 30:
            raise AppError("range_too_long", "请假范围不能超过 30 天", 400)
        available, _ = await leave_options(db, person, date_from, date_to)
        shift_ids = [o["duty_shift_id"] for o in available]
        if not shift_ids:
            raise AppError("no_available_shift", "范围内无可用班次", 400)

    if not shift_ids:
        raise AppError("no_shift", "请选择班次", 400)

    shifts = (await db.execute(
        select(DutyShift).where(DutyShift.id.in_(shift_ids))
    )).scalars().all()
    if len(shifts) != len(set(shift_ids)):
        raise AppError("invalid_shift", "存在无效班次", 400)
    for ds in shifts:
        if ds.original_person_id != person.id:
            raise AppError("not_yours", "只能对本人班次请假", 403)
        reason_msg = _skip_reason(ds, blocked, pending_changes)
        if reason_msg:
            raise AppError("shift_unavailable", f"班次不可请假：{reason_msg}", 409)

    dates = [ds.duty_date for ds in shifts]
    leave = LeaveRequest(
        room_id=person.room_id, person_id=person.id, leave_type=leave_type, reason=reason,
        date_from=min(dates), date_to=max(dates), status=LeaveStatus.pending,
    )
    db.add(leave)
    await db.flush()
    for ds in shifts:
        db.add(LeaveRequestItem(leave_request_id=leave.id, duty_shift_id=ds.id))
    await db.flush()
    return leave


async def rollback_unstarted(db: AsyncSession, leave: LeaveRequest,
                             reason: str = "请假已撤回") -> list[str]:
    """撤回/作废：仅回退未开始班次——撤销顶班任务、排班行恢复 scheduled、清 mark。"""
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    skipped: list[str] = []
    for item in items:
        ds = await db.get(DutyShift, item.duty_shift_id)
        if ds is None:
            continue
        if shift_started(ds):
            skipped.append(f"{ds.duty_date} {ds.shift_name}")
            continue
        coverages = (await db.execute(
            select(Coverage).where(Coverage.duty_shift_id == ds.id)
        )).scalars().all()
        for c in coverages:
            if c.status in (CoverageStatus.pending, CoverageStatus.effective):
                c.status = CoverageStatus.revoked
                await notify(db, c.assignee_id, "coverage_revoked", "顶班已撤销",
                             f"{ds.duty_date} {ds.shift_name} 的顶班已撤销（{reason}）",
                             "coverage", c.id)
        ds.actual_person_id = ds.original_person_id
        ds.status = DutyStatus.scheduled
        ds.leave_request_id = None
        ds.coverage_id = None
        ds.mark = DutyMark.none
    await db.flush()
    return skipped


async def notify(db: AsyncSession, person_id: int, type_: str, title: str, content: str,
                 ref_type: str | None = None, ref_id: int | None = None) -> None:
    db.add(Message(person_id=person_id, type=type_, title=title, content=content,
                   ref_type=ref_type, ref_id=ref_id))
