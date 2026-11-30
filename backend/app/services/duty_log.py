from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import DutyLog, DutyShift, Person
from app.models.enums import Role
from app.schemas.duty_log import DutyLogIn, DutyLogPatchIn

TZ = ZoneInfo("Asia/Shanghai")


def shift_bounds(ds: DutyShift) -> tuple[datetime, datetime]:
    """返回班次的北京时间起止；end<=start 视为跨天。"""
    start = datetime.combine(ds.duty_date, ds.start_time, tzinfo=TZ)
    end = datetime.combine(ds.duty_date, ds.end_time, tzinfo=TZ)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def is_editable(ds: DutyShift, now: datetime | None = None) -> bool:
    now = now or datetime.now(TZ)
    start, end = shift_bounds(ds)
    return start <= now <= end + timedelta(hours=24)


def can_fill(actor: Person, ds: DutyShift) -> bool:
    if actor.role == Role.director and actor.room_id == ds.room_id:
        return True
    return ds.actual_person_id == actor.id


async def upsert_log(db: AsyncSession, actor: Person, payload: DutyLogIn) -> DutyLog:
    ds = await db.get(DutyShift, payload.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if actor.role != Role.admin and ds.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if not can_fill(actor, ds):
        raise AppError("forbidden", "仅当班人或机房主任可填写日志", 403)
    if not is_editable(ds):
        raise AppError("window_closed", "不在可填写时间窗内", 409)

    log = (await db.execute(
        select(DutyLog).where(DutyLog.duty_shift_id == ds.id)
    )).scalar_one_or_none()
    data = payload.model_dump(exclude={"duty_shift_id"})
    if log is None:
        log = DutyLog(duty_shift_id=ds.id, room_id=ds.room_id, author_id=actor.id, **data)
        db.add(log)
    else:
        if log.author_id != actor.id and not (actor.role == Role.director and actor.room_id == ds.room_id):
            raise AppError("forbidden", "仅填写人或主任可修改", 403)
        for key, value in data.items():
            setattr(log, key, value)
    await db.flush()
    return log


async def update_log(db: AsyncSession, actor: Person, log_id: int, patch: DutyLogPatchIn) -> DutyLog:
    log = await db.get(DutyLog, log_id)
    if log is None:
        raise AppError("not_found", "日志不存在", 404)
    if log.author_id != actor.id and not (actor.role == Role.director and actor.room_id == log.room_id):
        raise AppError("forbidden", "仅填写人或主任可修改", 403)
    ds = await db.get(DutyShift, log.duty_shift_id)
    if ds is None or not is_editable(ds):
        raise AppError("window_closed", "日志已超过可修改时限", 409)
    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(log, key, value)
    await db.flush()
    return log


async def safe_days(db: AsyncSession, room_id: int) -> int:
    """自最近一条安播事故日志的次日（或机房首个排班日）起算。"""
    last_incident = (await db.execute(
        select(DutyShift.duty_date)
        .join(DutyLog, DutyLog.duty_shift_id == DutyShift.id)
        .where(DutyShift.room_id == room_id, DutyLog.has_broadcast_incident.is_(True))
        .order_by(DutyShift.duty_date.desc())
        .limit(1)
    )).scalar_one_or_none()
    if last_incident is None:
        last_incident = (await db.execute(
            select(func.min(DutyShift.duty_date)).where(DutyShift.room_id == room_id)
        )).scalar_one_or_none()
    anchor = last_incident or date.today()
    return max((date.today() - anchor).days, 0)
