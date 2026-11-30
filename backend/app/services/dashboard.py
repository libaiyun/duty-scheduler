from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Coverage, DutyShift, LeaveRequest, Message, Person, SubstituteRequest, SwapRequest
from app.models.enums import CoverageStatus, DutyStatus, LeaveStatus, SubstituteStatus, SwapStatus
from app.services.duty_log import safe_days


async def overview(db: AsyncSession, actor: Person, room_id: int | None) -> dict:
    today = date.today()
    rid = room_id if room_id is not None else actor.room_id

    today_shifts: list[dict] = []
    if rid is not None:
        rows = (await db.execute(
            select(DutyShift).where(DutyShift.room_id == rid, DutyShift.duty_date == today)
            .order_by(DutyShift.start_time, DutyShift.slot_index)
        )).scalars().all()
        person_ids = {r.actual_person_id for r in rows}
        names: dict[int, str] = {}
        if person_ids:
            names = dict((await db.execute(
                select(Person.id, Person.name).where(Person.id.in_(person_ids))
            )).all())
        today_shifts = [
            {"duty_shift_id": r.id, "shift_name": r.shift_name,
             "start_time": r.start_time.strftime("%H:%M"), "end_time": r.end_time.strftime("%H:%M"),
             "person_name": names.get(r.actual_person_id), "status": r.status.value, "mark": r.mark.value}
            for r in rows
        ]

    my_upcoming = [
        {"duty_shift_id": r.id, "duty_date": r.duty_date.isoformat(), "shift_name": r.shift_name,
         "start_time": r.start_time.strftime("%H:%M"), "end_time": r.end_time.strftime("%H:%M")}
        for r in (await db.execute(
            select(DutyShift).where(DutyShift.actual_person_id == actor.id, DutyShift.duty_date >= today)
            .order_by(DutyShift.duty_date, DutyShift.start_time).limit(5)
        )).scalars().all()
    ]

    async def _count(stmt) -> int:
        return (await db.execute(stmt)).scalar_one() or 0

    pending = {
        "coverages": await _count(select(func.count(Coverage.id)).where(
            Coverage.assignee_id == actor.id, Coverage.status == CoverageStatus.pending)),
        "swaps": await _count(select(func.count(SwapRequest.id)).where(
            SwapRequest.target_id == actor.id, SwapRequest.status == SwapStatus.pending)),
        "substitutes": await _count(select(func.count(SubstituteRequest.id)).where(
            SubstituteRequest.substitute_id == actor.id, SubstituteRequest.status == SubstituteStatus.pending)),
    }
    if rid is not None:
        pending["leaves"] = await _count(select(func.count(LeaveRequest.id)).where(
            LeaveRequest.room_id == rid, LeaveRequest.status == LeaveStatus.pending))
        pending["conflicts"] = await _count(select(func.count(DutyShift.id)).where(
            DutyShift.room_id == rid, DutyShift.status == DutyStatus.conflict))
        pending["leave_pending"] = await _count(select(func.count(DutyShift.id)).where(
            DutyShift.room_id == rid, DutyShift.status == DutyStatus.leave_pending))

    unread = await _count(select(func.count(Message.id)).where(
        Message.person_id == actor.id, Message.is_read.is_(False)))

    return {
        "room_id": rid, "today": today.isoformat(), "today_shifts": today_shifts,
        "my_upcoming": my_upcoming, "pending": pending,
        "safe_days": await safe_days(db, rid) if rid is not None else None,
        "unread_messages": unread,
    }
