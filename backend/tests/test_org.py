import uuid

from app.core.security import create_access_token
from app.models import Person
from app.models.enums import Role


def _auth(role: Role, room_id=None, pid=99) -> dict:
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_admin_creates_station_and_room(client, session):
    admin = Person(id=99, name="admin", role=Role.admin)
    session.add(admin)
    await session.commit()
    r = await client.post("/api/v1/stations", json={"name": f"重庆广播发射台-{uuid.uuid4().hex[:8]}"},
                          headers=_auth(Role.admin))
    assert r.status_code == 201
    sid = r.json()["id"]
    r2 = await client.post("/api/v1/rooms", json={"station_id": sid, "name": "中波机房"}, headers=_auth(Role.admin))
    assert r2.status_code == 201
    assert r2.json()["station_id"] == sid


async def test_director_cannot_create_station(client, session):
    d = Person(id=98, name="dir", role=Role.director)
    session.add(d)
    await session.commit()
    r = await client.post("/api/v1/stations", json={"name": "X"}, headers=_auth(Role.director, 1, 98))
    assert r.status_code == 403
