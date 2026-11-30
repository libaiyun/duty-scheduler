from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import Person
from app.services.dashboard import overview

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def get_dashboard(room_id: int | None = None, db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> dict:
    return await overview(db, actor, resolve_room(actor, room_id))
