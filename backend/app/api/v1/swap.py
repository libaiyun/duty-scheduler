from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import Person, SwapRequest
from app.models.enums import Role
from app.schemas.swap import SwapCreateIn, SwapOut
from app.services import swap as svc

router = APIRouter(prefix="/swaps", tags=["swaps"])
director = require_roles(Role.director)


@router.post("", response_model=SwapOut, status_code=201)
async def create(body: SwapCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await svc.create_swap(db, actor, body.target_id, body.pairs)
    await db.commit()
    await db.refresh(sw)
    return sw


@router.get("", response_model=list[SwapOut])
async def list_swaps(db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    stmt = select(SwapRequest).order_by(SwapRequest.id.desc())
    if actor.role != Role.admin:
        stmt = stmt.where(SwapRequest.room_id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()


async def _get(db, sid):
    sw = await db.get(SwapRequest, sid)
    if not sw:
        raise not_found("换班单不存在")
    return sw


@router.post("/{sid}/confirm", response_model=SwapOut)
async def confirm(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.confirm(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/reject", response_model=SwapOut)
async def reject(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.reject(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/director-reject", response_model=SwapOut)
async def director_reject(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sw = await _get(db, sid)
    await svc.director_reject(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/cancel", response_model=SwapOut)
async def cancel(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.cancel(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw
