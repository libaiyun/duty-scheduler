from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import conflict, not_found
from app.db.session import get_session
from app.models import Person, Room, Station
from app.models.enums import Role
from app.schemas.org import RoomIn, RoomOut, StationIn, StationOut

router = APIRouter(tags=["org"])
admin_only = require_roles(Role.admin)
room_viewer = require_roles(Role.director, Role.admin)


@router.get("/stations", response_model=list[StationOut])
async def list_stations(db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    rows = (await db.execute(select(Station).order_by(Station.id))).scalars().all()
    return rows


@router.post("/stations", response_model=StationOut, status_code=201)
async def create_station(body: StationIn, db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    exists = (await db.execute(select(Station).where(Station.name == body.name))).scalar_one_or_none()
    if exists is not None:
        raise conflict("台站名称已存在")
    st = Station(name=body.name)
    db.add(st)
    await db.commit()
    await db.refresh(st)
    return st


@router.get("/rooms", response_model=list[RoomOut])
async def list_rooms(db: AsyncSession = Depends(get_session), actor: Person = Depends(room_viewer)):
    stmt = select(Room).order_by(Room.id)
    if actor.role == Role.director:
        stmt = stmt.where(Room.id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()


@router.post("/rooms", response_model=RoomOut, status_code=201)
async def create_room(body: RoomIn, db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    if await db.get(Station, body.station_id) is None:
        raise not_found("台站不存在")
    dup = (await db.execute(
        select(Room).where(Room.station_id == body.station_id, Room.name == body.name)
    )).scalar_one_or_none()
    if dup is not None:
        raise conflict("该台站下已存在同名机房")
    room = Room(station_id=body.station_id, name=body.name)
    db.add(room)
    await db.commit()
    await db.refresh(room)
    return room
