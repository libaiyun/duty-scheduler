from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def write_audit(db: AsyncSession, actor_id: int, action: str, room_id: int | None = None,
                target_type: str | None = None, target_id: int | None = None,
                detail: dict | None = None) -> None:
    """在调用方事务内追加审计记录，由调用方统一 commit。"""
    db.add(AuditLog(actor_id=actor_id, action=action, room_id=room_id,
                    target_type=target_type, target_id=target_id, detail=detail))
