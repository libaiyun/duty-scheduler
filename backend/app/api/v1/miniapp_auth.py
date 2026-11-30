import random
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError
from app.core.security import create_access_token, create_refresh_token
from app.db.session import get_session
from app.models import MiniappBindCode, Person
from app.models.enums import PersonStatus
from app.schemas.miniapp import BindIn, MiniappLoginOut

router = APIRouter(prefix="/auth/miniapp", tags=["auth-miniapp"])


def _token_out(person: Person) -> MiniappLoginOut:
    return MiniappLoginOut(
        status="ok",
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
        person_id=person.id, role=person.role.value, room_id=person.room_id,
    )


@router.post("/bind-code")
async def create_bind_code(db: AsyncSession = Depends(get_session),
                           actor: Person = Depends(get_current_person)) -> dict:
    await db.execute(
        update(MiniappBindCode)
        .where(MiniappBindCode.person_id == actor.id, MiniappBindCode.used.is_(False))
        .values(used=True)
    )
    code = f"{random.randint(0, 999999):06d}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    db.add(MiniappBindCode(person_id=actor.id, code=code, expires_at=expires))
    await db.commit()
    return {"code": code, "expires_at": expires.isoformat()}


@router.post("/bind", response_model=MiniappLoginOut)
async def bind(body: BindIn, x_wx_openid: str | None = Header(default=None, alias="X-WX-OPENID"),
               db: AsyncSession = Depends(get_session)) -> MiniappLoginOut:
    if not x_wx_openid:
        raise AppError("missing_openid", "缺少微信身份，请从小程序内访问", 400)
    row = (await db.execute(
        select(MiniappBindCode)
        .where(MiniappBindCode.code == body.code, MiniappBindCode.used.is_(False))
        .order_by(MiniappBindCode.id.desc())
    )).scalars().first()
    if row is None:
        raise AppError("invalid_code", "绑定码无效", 400)
    if row.expires_at <= datetime.now(timezone.utc):
        raise AppError("code_expired", "绑定码已过期", 400)
    person = await db.get(Person, row.person_id)
    if person is None or person.status != PersonStatus.active:
        raise AppError("account_disabled", "账号不可用", 403)
    taken = (await db.execute(
        select(Person.id).where(Person.openid == x_wx_openid, Person.id != person.id)
    )).scalar_one_or_none()
    if taken is not None:
        raise AppError("openid_taken", "该微信已绑定其他账号", 409)
    person.openid = x_wx_openid
    row.used = True
    await db.commit()
    await db.refresh(person)
    return _token_out(person)


@router.post("/login", response_model=MiniappLoginOut)
async def login(x_wx_openid: str | None = Header(default=None, alias="X-WX-OPENID"),
                db: AsyncSession = Depends(get_session)) -> MiniappLoginOut:
    if not x_wx_openid:
        raise AppError("missing_openid", "缺少微信身份，请从小程序内访问", 400)
    person = (await db.execute(
        select(Person).where(Person.openid == x_wx_openid)
    )).scalar_one_or_none()
    if person is None or person.status != PersonStatus.active:
        return MiniappLoginOut(status="unbound")
    return _token_out(person)
