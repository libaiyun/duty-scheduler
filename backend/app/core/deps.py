from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_token
from app.db.session import get_session
from app.models import Person
from app.models.enums import Role

bearer = HTTPBearer(auto_error=False)


async def get_current_person(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_session),
) -> Person:
    if cred is None:
        raise AppError("unauthorized", "未登录", 401)
    try:
        payload = decode_token(cred.credentials)
    except Exception:
        raise AppError("unauthorized", "登录已失效", 401)
    if payload.get("type") != "access":
        raise AppError("unauthorized", "登录已失效", 401)
    person = await db.get(Person, int(payload["sub"]))
    if not person or person.status.value != "active":
        raise AppError("unauthorized", "账号不可用", 401)
    return person


def require_roles(*roles: Role):
    async def _dep(person: Person = Depends(get_current_person)) -> Person:
        if person.role not in roles:
            raise AppError("forbidden", "无权访问", 403)
        return person

    return _dep
