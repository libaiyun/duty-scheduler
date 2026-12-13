from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.db.session import get_session
from app.models import Holiday, Person
from app.models.enums import Role
from app.schemas.system import HolidayIn, HolidayOut, HolidaySyncIn
from app.seeds.demo import reset_demo
from app.services.audit import write_audit
from app.services.holidays import sync_year

router = APIRouter(prefix="/system", tags=["system"])


@router.post("/reset-demo")
async def reset_demo_endpoint(db: AsyncSession = Depends(get_session),
                              _: Person = Depends(require_roles(Role.admin))) -> dict:
    result = await reset_demo(db)
    write_audit(db, result["admin_id"], "system.reset_demo", None, "system", None)
    await db.commit()
    return result


@router.get("/holidays", response_model=list[HolidayOut])
async def list_holidays(year: int | None = None, db: AsyncSession = Depends(get_session),
                        _: Person = Depends(get_current_person)) -> list[Holiday]:
    stmt = select(Holiday).order_by(Holiday.holiday_date)
    if year is not None:
        stmt = stmt.where(Holiday.holiday_date.between(date(year, 1, 1), date(year, 12, 31)))
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/holidays/sync")
async def sync_holidays(body: HolidaySyncIn, db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(require_roles(Role.admin))) -> dict:
    return await sync_year(db, actor, body.source, body.year, body.url, body.content)


@router.post("/holidays", response_model=HolidayOut, status_code=201)
async def create_holiday(body: HolidayIn, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(require_roles(Role.admin))) -> Holiday:
    holiday = Holiday(**body.model_dump())
    db.add(holiday)
    write_audit(db, actor.id, "holiday.create", None, "holiday", None, body.model_dump(mode="json"))
    await db.commit()
    await db.refresh(holiday)
    return holiday
