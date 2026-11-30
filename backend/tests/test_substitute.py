from datetime import date, timedelta, time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_substitute_confirm(client, session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add_all([a, b]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=2), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    session.add(ds); await session.commit()
    resp = await client.post("/api/v1/substitutes", json={"substitute_id": b.id, "duty_shift_id": ds.id},
                             headers=_auth(a.id, Role.operator, r.id))
    rid = resp.json()["id"]
    conf = await client.post(f"/api/v1/substitutes/{rid}/confirm", headers=_auth(b.id, Role.operator, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"
