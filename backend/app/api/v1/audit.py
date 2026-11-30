from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_session
from app.models import AuditLog, Person
from app.models.enums import Role

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
async def list_audit_logs(room_id: int | None = None, action: str | None = None,
                          actor_id: int | None = None,
                          date_from: datetime | None = None, date_to: datetime | None = None,
                          limit: int = Query(200, ge=1, le=1000),
                          db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(require_roles(Role.director, Role.admin))) -> list[dict]:
    stmt = select(AuditLog)
    if actor.role == Role.director:
        stmt = stmt.where(AuditLog.room_id == actor.room_id)
    elif room_id is not None:
        stmt = stmt.where(AuditLog.room_id == room_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    rows = (await db.execute(stmt.order_by(AuditLog.id.desc()).limit(limit))).scalars().all()
    return [
        {"id": r.id, "room_id": r.room_id, "actor_id": r.actor_id, "action": r.action,
         "target_type": r.target_type, "target_id": r.target_id, "detail": r.detail,
         "created_at": r.created_at.isoformat()}
        for r in rows
    ]
