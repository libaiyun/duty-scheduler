from datetime import date, timedelta, time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed_shift(session, days_ahead=3):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=days_ahead), shift_def_id=sh.id,
                   slot_index=0, shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                   required_count=1, original_person_id=op.id, actual_person_id=op.id)
    session.add(ds); await session.flush()
    return r, op, ds


async def test_operator_creates_leave_by_shift_ids(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "婚假", "reason": "结婚", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending"
    assert len(resp.json()["items"]) == 1


async def test_create_leave_by_date_range(client, session):
    r, op, ds = await _seed_shift(session, days_ahead=3)
    await session.commit()
    d0, d1 = date.today() + timedelta(days=2), date.today() + timedelta(days=5)
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "年假", "reason": "休息", "date_from": str(d0), "date_to": str(d1),
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert len(resp.json()["items"]) == 1


async def test_director_rejects_leave(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    leave_id = created.json()["id"]
    resp = await client.post(f"/api/v1/leaves/{leave_id}/reject", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
