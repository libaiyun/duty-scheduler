from datetime import date, timedelta, time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add_all([a, b]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    d0 = date.today() + timedelta(days=2)
    sa = DutyShift(room_id=r.id, duty_date=d0, shift_def_id=sh.id, slot_index=0, shift_name="早班",
                   start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    sb = DutyShift(room_id=r.id, duty_date=d0 + timedelta(days=1), shift_def_id=sh.id, slot_index=1, shift_name="早班",
                   start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=b.id, actual_person_id=b.id)
    session.add_all([sa, sb]); await session.flush()
    return r, a, b, sa, sb


async def test_swap_confirm_effective(client, session):
    r, a, b, sa, sb = await _seed(session)
    await session.commit()
    resp = await client.post("/api/v1/swaps", json={
        "target_id": b.id, "pairs": [{"initiator_shift_id": sa.id, "target_shift_id": sb.id}],
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 201
    sid = resp.json()["id"]
    conf = await client.post(f"/api/v1/swaps/{sid}/confirm", headers=_auth(b.id, Role.operator, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"
