from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, forbidden, not_found
from app.core.security import hash_password
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import Person
from app.models.enums import PersonStatus, Role
from app.schemas.person import PersonCreateIn, PersonOut, PersonUpdateIn

router = APIRouter(prefix="/persons", tags=["persons"])
manager = require_roles(Role.director, Role.admin)


@router.get("", response_model=list[PersonOut])
async def list_persons(
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(manager),
):
    rid = resolve_room(actor, room_id)
    stmt = select(Person).order_by(Person.id)
    if rid is not None:
        stmt = stmt.where(Person.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=PersonOut, status_code=201)
async def create_person(body: PersonCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    if actor.role == Role.director:
        body.room_id = actor.room_id
        if body.role == Role.admin:
            raise forbidden("主任不能创建系统管理员")
    if body.room_id is None and body.role != Role.admin:
        raise AppError("room_required", "非管理员必须指定机房", 400)
    if (await db.execute(select(Person).where(Person.username == body.username))).scalar_one_or_none():
        raise AppError("duplicate_username", "登录名已存在", 409)
    p = Person(
        room_id=body.room_id, name=body.name, employee_no=body.employee_no, role=body.role,
        phone=body.phone, username=body.username, password_hash=hash_password(body.password),
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


@router.patch("/{person_id}", response_model=PersonOut)
async def update_person(person_id: int, body: PersonUpdateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
        if body.role == Role.admin:
            raise forbidden("主任不能设系统管理员")
    if actor.id == p.id and body.role is not None and body.role != p.role:
        raise forbidden("不能修改自己的角色")
    if body.name is not None:
        p.name = body.name
    if body.phone is not None:
        p.phone = body.phone
    if body.role is not None:
        p.role = body.role
    if body.password:
        p.password_hash = hash_password(body.password)
    await db.commit()
    await db.refresh(p)
    return p


@router.post("/{person_id}/disable", response_model=PersonOut)
async def disable_person(person_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
    if actor.id == p.id:
        raise forbidden("不能停用自己")
    from datetime import date as _date
    from sqlalchemy import select as _select
    from app.models import DutyShift as _DutyShift

    today = _date.today()
    future = (await db.execute(
        _select(_DutyShift.id).where(
            _DutyShift.original_person_id == p.id,
            _DutyShift.duty_date >= today,
        )
    )).scalars().all()
    if future:
        raise AppError("has_future_shifts", f"存在 {len(future)} 个未来未开始班次，请先重排清理", 409)
    p.status = PersonStatus.disabled
    await db.commit()
    await db.refresh(p)
    return p


@router.post("/{person_id}/enable", response_model=PersonOut)
async def enable_person(person_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
    p.status = PersonStatus.active
    await db.commit()
    await db.refresh(p)
    return p
