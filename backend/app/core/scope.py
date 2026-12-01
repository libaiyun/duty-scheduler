from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Person, Room
from app.models.enums import Role


def ensure_room_access(actor: Person, room_id: int) -> None:
    """非 admin 只能访问本人机房。"""
    if actor.role == Role.admin:
        return
    if actor.room_id != room_id:
        raise AppError("forbidden", "无权访问其他机房数据", 403)


def resolve_room(actor: Person, room_id: int | None) -> int | None:
    """admin 可指定/为空；其他角色强制为本人机房。"""
    if actor.role == Role.admin:
        return room_id
    if actor.room_id is None:
        raise AppError("forbidden", "当前账号无机房归属", 403)
    if room_id is not None and room_id != actor.room_id:
        raise AppError("forbidden", "无权访问其他机房数据", 403)
    return actor.room_id


async def resolve_room_or_first(db: AsyncSession, actor: Person, room_id: int | None) -> int | None:
    """admin 未指定机房时落到第一个启用机房，避免管理端页面全空。"""
    rid = resolve_room(actor, room_id)
    if rid is None and actor.role == Role.admin:
        rid = (await db.execute(
            select(Room.id).where(Room.status == "active").order_by(Room.id)
        )).scalars().first()
    return rid
