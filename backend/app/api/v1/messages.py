from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.db.session import get_session
from app.models import Message, Person
from app.schemas.message import MessageOut

router = APIRouter(prefix="/messages", tags=["messages"])


@router.get("", response_model=list[MessageOut])
async def list_messages(unread_only: bool = False, limit: int = Query(50, ge=1, le=200),
                        db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> list[Message]:
    stmt = select(Message).where(Message.person_id == actor.id)
    if unread_only:
        stmt = stmt.where(Message.is_read.is_(False))
    rows = (await db.execute(stmt.order_by(Message.created_at.desc()).limit(limit))).scalars().all()
    return list(rows)


@router.get("/unread-count")
async def unread_count(db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)) -> dict:
    count = (await db.execute(
        select(func.count(Message.id)).where(
            Message.person_id == actor.id, Message.is_read.is_(False))
    )).scalar_one()
    return {"count": count or 0}


@router.post("/{message_id}/read", response_model=MessageOut)
async def read_message(message_id: int, db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)) -> Message:
    msg = await db.get(Message, message_id)
    if msg is None or msg.person_id != actor.id:
        raise not_found("消息不存在")
    msg.is_read = True
    await db.commit()
    await db.refresh(msg)
    return msg


@router.post("/read-all")
async def read_all(db: AsyncSession = Depends(get_session),
                   actor: Person = Depends(get_current_person)) -> dict:
    await db.execute(
        update(Message).where(Message.person_id == actor.id, Message.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return {"ok": True}
