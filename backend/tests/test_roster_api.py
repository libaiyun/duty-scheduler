from datetime import date, timedelta, time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_roster_range_query(client, session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    today = date.today()
    session.add(DutyShift(room_id=r.id, duty_date=today, shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=d.id, actual_person_id=d.id))
    await session.commit()
    resp = await client.get("/api/v1/roster", params={"date_from": str(today), "date_to": str(today)},
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_disable_blocked_by_future_shift(client, session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    session.add(DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=3), shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=op.id, actual_person_id=op.id))
    await session.commit()
    resp = await client.post(f"/api/v1/persons/{op.id}/disable", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 409
