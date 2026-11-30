import uuid

from app.core.security import create_access_token
from app.models import Person, Room, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_director_creates_shift_in_own_room(client, session):
    st = Station(name=f"台A-{uuid.uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.commit()
    resp = await client.post("/api/v1/shifts", json={
        "name": "早班", "start_time": "00:00:00", "end_time": "08:00:00", "required_count": 2,
    }, headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 201
    assert resp.json()["room_id"] == r.id
