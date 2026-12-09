from fastapi import APIRouter, Depends
from sqlalchemy import delete as sa_delete, select, update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, forbidden, not_found
from app.core.security import hash_password
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyShift, Person
from app.models.enums import PersonStatus, Role
from app.schemas.person import PersonCreateIn, PersonOut, PersonUpdateIn
from app.services.person_username import generate_unique_username

router = APIRouter(prefix="/persons", tags=["persons"])
manager = require_roles(Role.director, Role.admin)


@router.get("", response_model=list[PersonOut])
async def list_persons(
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    # operator/maintenance 只能看自己机房；director/admin 可指定或跨机房
    if actor.role not in (Role.director, Role.admin) and room_id is None:
        room_id = actor.room_id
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
    if body.role == Role.admin:
        raise forbidden("不能创建系统管理员账号")
    if body.room_id is None and body.role != Role.admin:
        raise AppError("room_required", "非管理员必须指定机房", 400)

    username = (body.username or "").strip()
    if username:
        if (await db.execute(select(Person).where(Person.username == username))).scalar_one_or_none():
            raise AppError("duplicate_username", "登录名已存在", 409)
    else:
        username = await generate_unique_username(db, body.name)

    p = Person(
        room_id=body.room_id, name=body.name, employee_no=body.employee_no, role=body.role,
        phone=body.phone, username=username,
        password_hash=hash_password(body.password or "123456"),
    )
    db.add(p)
    await db.flush()
    if not p.employee_no:
        p.employee_no = f"EMP{p.id:04d}"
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
        if body.room_id is not None and body.room_id != p.room_id:
            raise forbidden("主任不能变更人员机房")
    if p.role == Role.admin and body.role is not None and body.role != Role.admin:
        raise forbidden("系统管理员账号角色不可变更")
    if body.role == Role.admin and p.role != Role.admin:
        raise forbidden("不能将其他账号提升为系统管理员")
    if actor.id == p.id and body.role is not None and body.role != p.role:
        raise forbidden("不能修改自己的角色")

    new_role = body.role if body.role is not None else p.role
    new_room = body.room_id if body.room_id is not None else p.room_id
    if actor.role == Role.director:
        new_room = p.room_id
    if new_role == Role.admin:
        new_room = None
    elif new_room is None:
        raise AppError("room_required", "非管理员必须指定机房", 400)
    if new_room is None:
        p.room_id = None
    elif new_room != p.room_id:
        from datetime import date as _date
        from app.models import DutyShift as _DutyShift, Room as _Room

        if await db.get(_Room, new_room) is None:
            raise AppError("room_not_found", "机房不存在", 400)
        future = (await db.execute(
            select(_DutyShift.id).where(
                _DutyShift.original_person_id == p.id,
                _DutyShift.duty_date >= _date.today(),
            )
        )).scalars().all()
        if future:
            raise AppError("has_future_shifts", f"存在 {len(future)} 个未来班次，请先重排后再变更机房", 409)
        p.room_id = new_room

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
    if p.role == Role.admin:
        raise forbidden("系统管理员账号不能被停用")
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


@router.delete("/{person_id}", status_code=204)
async def delete_person(person_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
    if actor.id == p.id:
        raise forbidden("不能删除自己")
    if p.role == Role.admin:
        raise forbidden("系统管理员账号不能被删除")
    has_shift = (await db.execute(
        select(DutyShift.id).where(
            (DutyShift.original_person_id == person_id) | (DutyShift.actual_person_id == person_id)
        ).limit(1)
    )).scalar_one_or_none()
    if has_shift is not None:
        raise AppError("person_in_use", "该人员存在排班记录（含历史），无法删除，请改用停用", 409)

    # 无排班记录的人员：清理模板配置中的引用后再删除，历史模板版本本身保留
    await db.execute(sa_delete(CycleTemplateSlot).where(CycleTemplateSlot.person_id == person_id))
    await db.execute(sa_update(CycleTemplate).where(CycleTemplate.created_by == person_id).values(created_by=None))
    await db.execute(sa_update(CycleTemplateVersion).where(CycleTemplateVersion.created_by == person_id).values(created_by=None))

    await db.delete(p)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise AppError("person_in_use", "该人员存在日志、消息等业务记录，无法删除，请改用停用", 409)
