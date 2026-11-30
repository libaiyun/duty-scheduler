from datetime import time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_create_template_and_version_increment(client, session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.commit()
    headers = _auth(d.id, Role.director, r.id)
    body = {"cycle_days": 2, "effective_from": "2026-12-01",
            "slots": [{"day_index": 1, "shift_def_id": sh.id, "person_id": op.id, "slot_index": 0}]}
    r1 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r1.status_code == 201
    assert r1.json()["version"] == 1
    r2 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r2.json()["version"] == 2
