from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.core.scope import ensure_room_access, resolve_room_or_first
from app.db.session import get_session
from app.models import Person
from app.models.enums import Role
from app.services.attendance import monthly, person_detail

router = APIRouter(prefix="/attendance", tags=["attendance"])


@router.get("/monthly")
async def get_monthly(room_id: int | None = None,
                      year: int = Query(ge=2000, le=2100),
                      month: int = Query(ge=1, le=12),
                      db: AsyncSession = Depends(get_session),
                      actor: Person = Depends(get_current_person)) -> dict:
    rid = await resolve_room_or_first(db, actor, room_id)
    if rid is None:
        return {"year": year, "month": month, "columns": [], "rows": []}
    return await monthly(db, rid, year, month)


@router.get("/person/{person_id}")
async def get_person_detail(person_id: int,
                            year: int = Query(ge=2000, le=2100),
                            month: int = Query(ge=1, le=12),
                            db: AsyncSession = Depends(get_session),
                            actor: Person = Depends(get_current_person)) -> dict:
    person = await db.get(Person, person_id)
    if person is None:
        raise not_found("人员不存在")
    if actor.role not in (Role.admin, Role.director) and actor.id != person.id:
        raise not_found("人员不存在")
    if person.room_id is not None:
        ensure_room_access(actor, person.room_id)
    return await person_detail(db, person, year, month)
