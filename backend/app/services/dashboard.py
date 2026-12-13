from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Coverage, DutyLog, DutyShift, LeaveRequest, Message, Person, SubstituteRequest, SwapRequest,
)
from app.models.enums import CoverageStatus, DutyStatus, LeaveStatus, SubstituteStatus, SwapStatus
from app.services import weather
from app.services.duty_log import safe_days

TZ = ZoneInfo("Asia/Shanghai")
_WEEK = "一二三四五六日"


def _moment(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=TZ)


def _span(ds: DutyShift) -> tuple[datetime, datetime]:
    start = _moment(ds.duty_date, ds.start_time)
    end = _moment(ds.duty_date, ds.end_time)
    if ds.end_time <= ds.start_time:
        end += timedelta(days=1)
    return start, end


def _brief(ds: DutyShift, names: dict[int, str], now: datetime) -> dict:
    start, end = _span(ds)
    return {
        "duty_shift_id": ds.id,
        "duty_date": ds.duty_date.isoformat(),
        "shift_name": ds.shift_name,
        "start_time": ds.start_time.strftime("%H:%M"),
        "end_time": ds.end_time.strftime("%H:%M"),
        "start_at": start.isoformat(),
        "end_at": end.isoformat(),
        "person_name": names.get(ds.actual_person_id, ""),
        "original_person_name": names.get(ds.original_person_id, ""),
        "status": ds.status.value,
        "mark": ds.mark.value,
        "minutes_until_start": max(0, int((start - now).total_seconds() // 60)),
        "minutes_until_end": max(0, int((end - now).total_seconds() // 60)),
    }


async def _name_map(db: AsyncSession, rows: list[DutyShift]) -> dict[int, str]:
    ids = {r.actual_person_id for r in rows} | {r.original_person_id for r in rows}
    ids.discard(0)
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict((await db.execute(select(Person.id, Person.name).where(Person.id.in_(ids)))).all())


async def overview(db: AsyncSession, actor: Person, room_id: int | None) -> dict:
    now = datetime.now(TZ)
    today = now.date()
    rid = room_id if room_id is not None else actor.room_id

    today_shifts: list[dict] = []
    room_rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == rid,
            DutyShift.duty_date.between(today - timedelta(days=2), today + timedelta(days=2)),
        ).order_by(DutyShift.duty_date, DutyShift.start_time, DutyShift.slot_index)
    )).scalars().all() if rid is not None else []

    my_rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.actual_person_id == actor.id,
            DutyShift.duty_date.between(today - timedelta(days=1), today + timedelta(days=14)),
        ).order_by(DutyShift.duty_date, DutyShift.start_time)
    )).scalars().all()

    names = await _name_map(db, list(room_rows) + list(my_rows))
    if room_rows:
        today_shifts = [_brief(r, names, now) for r in room_rows if r.duty_date == today]

    spans = {r.id: _span(r) for r in room_rows}
    running = [r for r in room_rows if spans[r.id][0] <= now < spans[r.id][1]]
    past = sorted(
        (r for r in room_rows if spans[r.id][1] <= now),
        key=lambda r: spans[r.id][1],
    )
    future = sorted(
        (r for r in room_rows if spans[r.id][0] > now),
        key=lambda r: spans[r.id][0],
    )

    my_spans = {r.id: _span(r) for r in my_rows}
    on_duty_row = next((r for r in my_rows if my_spans[r.id][0] <= now < my_spans[r.id][1]), None)
    next_row = next((r for r in my_rows if my_spans[r.id][0] > now), None)

    recent_logs: list[dict] = []
    if rid is not None:
        logs = (await db.execute(
            select(DutyLog, DutyShift)
            .join(DutyShift, DutyShift.id == DutyLog.duty_shift_id)
            .where(DutyLog.room_id == rid)
            .order_by(DutyLog.created_at.desc())
            .limit(5)
        )).all()
        author_ids = {log.author_id for log, _ in logs}
        authors: dict[int, str] = {}
        if author_ids:
            authors = dict((await db.execute(
                select(Person.id, Person.name).where(Person.id.in_(author_ids))
            )).all())
        recent_logs = [
            {
                "id": log.id,
                "duty_date": ds.duty_date.isoformat(),
                "shift_name": ds.shift_name,
                "author_name": authors.get(log.author_id, ""),
                "conclusion": log.conclusion.value,
                "has_broadcast_incident": log.has_broadcast_incident,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log, ds in logs
        ]

    my_upcoming = [
        {"duty_shift_id": r.id, "duty_date": r.duty_date.isoformat(), "shift_name": r.shift_name,
         "start_time": r.start_time.strftime("%H:%M"), "end_time": r.end_time.strftime("%H:%M")}
        for r in my_rows if my_spans[r.id][0] >= now
    ][:5]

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
        "room_id": rid,
        "today": today.isoformat(),
        "now": now.isoformat(),
        "weekday": "星期" + _WEEK[now.weekday()],
        "today_shifts": today_shifts,
        "my_upcoming": my_upcoming,
        "on_duty": _brief(on_duty_row, names, now) if on_duty_row is not None else None,
        "next_shift": _brief(next_row, names, now) if next_row is not None else None,
        "room_now": [_brief(r, names, now) for r in running],
        "prev_shift": _brief(past[-1], names, now) if past else None,
        "next_room_shift": _brief(future[0], names, now) if future else None,
        "recent_logs": recent_logs,
        "weather": await weather.current_weather(),
        "pending": pending,
        "safe_days": await safe_days(db, rid) if rid is not None else None,
        "unread_messages": unread,
    }
