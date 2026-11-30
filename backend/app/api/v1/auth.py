from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError
from app.core.security import (
    create_access_token, create_refresh_token, decode_token, hash_password,
    verify_password,
)
from app.db.session import get_session
from app.models import Person
from app.schemas.auth import ChangePasswordIn, LoginIn, RefreshIn, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_session)) -> TokenOut:
    person = (await db.execute(select(Person).where(Person.username == body.username))).scalar_one_or_none()
    if not person or not person.password_hash or not verify_password(body.password, person.password_hash):
        raise AppError("invalid_credentials", "账号或密码错误", 401)
    if person.status.value != "active":
        raise AppError("account_disabled", "账号已停用", 403)
    return TokenOut(
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
    )


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_session)) -> TokenOut:
    try:
        payload = decode_token(body.refresh_token)
    except Exception:
        raise AppError("invalid_token", "刷新令牌无效", 401)
    if payload.get("type") != "refresh":
        raise AppError("invalid_token", "刷新令牌无效", 401)
    person = await db.get(Person, int(payload["sub"]))
    if not person or person.status.value != "active":
        raise AppError("account_disabled", "账号不可用", 403)
    return TokenOut(
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
    )


@router.post("/change-password")
async def change_password(
    body: ChangePasswordIn,
    person: Person = Depends(get_current_person),
    db: AsyncSession = Depends(get_session),
) -> dict:
    if not person.password_hash or not verify_password(body.old_password, person.password_hash):
        raise AppError("invalid_credentials", "原密码错误", 400)
    person.password_hash = hash_password(body.new_password)
    await db.flush()
    return {"status": "ok"}
