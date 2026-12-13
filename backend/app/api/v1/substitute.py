from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.db.session import get_session
from app.models import Person, SubstituteRequest
from app.models.enums import Role
from app.schemas.substitute import SubstituteCandidateOut, SubstituteCreateIn, SubstituteOut
from app.services import substitute as svc

router = APIRouter(prefix="/substitutes", tags=["substitutes"])


@router.post("", response_model=SubstituteOut, status_code=201)
async def create(body: SubstituteCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await svc.create_substitute(db, actor, body.substitute_id, body.duty_shift_id)
    await db.commit(); await db.refresh(req)
    return req


@router.get("", response_model=list[SubstituteOut])
async def list_all(db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    stmt = select(SubstituteRequest).order_by(SubstituteRequest.id.desc())
    if actor.role != Role.admin:
        stmt = stmt.where(SubstituteRequest.room_id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()


@router.get("/availability", response_model=list[SubstituteCandidateOut])
async def availability(shift_ids: str, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    ids = [int(x) for x in shift_ids.split(",") if x.strip()]
    return await svc.substitute_candidates(db, actor, ids)


async def _get(db, rid):
    req = await db.get(SubstituteRequest, rid)
    if not req:
        raise not_found("代班单不存在")
    return req


@router.post("/{rid}/confirm", response_model=SubstituteOut)
async def confirm(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.confirm(db, req, actor)
    await db.commit(); await db.refresh(req); return req


@router.post("/{rid}/reject", response_model=SubstituteOut)
async def reject(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.reject(db, req, actor)
    await db.commit(); await db.refresh(req); return req


@router.post("/{rid}/cancel", response_model=SubstituteOut)
async def cancel(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.cancel(db, req, actor)
    await db.commit(); await db.refresh(req); return req
