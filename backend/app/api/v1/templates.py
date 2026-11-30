from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplate, CycleTemplateSlot, Person
from app.models.enums import Role
from app.schemas.template import SlotOut, TemplateIn, TemplateOut
from app.services.templates import create_template

router = APIRouter(prefix="/templates", tags=["templates"])
director = require_roles(Role.director)


async def _to_out(db: AsyncSession, t: CycleTemplate) -> TemplateOut:
    slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.template_id == t.id)
    )).scalars().all()
    return TemplateOut(
        id=t.id, room_id=t.room_id, version=t.version, cycle_days=t.cycle_days,
        effective_from=t.effective_from, status=t.status.value,
        slots=[SlotOut(day_index=s.day_index, shift_def_id=s.shift_def_id, person_id=s.person_id,
                       slot_index=s.slot_index) for s in slots],
    )


@router.get("", response_model=list[TemplateOut])
async def list_templates(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(CycleTemplate).order_by(CycleTemplate.version.desc())
    if rid is not None:
        stmt = stmt.where(CycleTemplate.room_id == rid)
    temps = (await db.execute(stmt)).scalars().all()
    return [await _to_out(db, t) for t in temps]


@router.get("/{template_id}", response_model=TemplateOut)
async def get_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    return await _to_out(db, t)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_tpl(body: TemplateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, body.room_id)
    t = await create_template(db, rid, body.cycle_days, body.effective_from, body.slots, actor.id)
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)


from app.services.resort import resort_roster  # noqa: E402


@router.post("/{template_id}/apply")
async def apply_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    conflicts = await resort_roster(db, t.room_id, t.effective_from, days=90)
    await db.commit()
    return {"conflict_count": len(conflicts), "conflict_ids": [c.id for c in conflicts]}
