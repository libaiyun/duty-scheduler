from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.models import Room
from app.services.roster import expand_roster

scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


async def extend_all_rooms(db: AsyncSession, start: date, end: date) -> int:
    total = 0
    room_ids = (await db.execute(
        select(Room.id).where(Room.status == "active")
    )).scalars().all()
    for rid in room_ids:
        total += await expand_roster(db, rid, start, end)
    return total


async def daily_extend() -> int:
    async with SessionLocal() as db:
        today = date.today()
        total = await extend_all_rooms(db, today, today + timedelta(days=120))
        await db.commit()
        return total


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(daily_extend, CronTrigger(hour=1, minute=0),
                      id="daily_extend", replace_existing=True)
    scheduler.start()


def shutdown_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
