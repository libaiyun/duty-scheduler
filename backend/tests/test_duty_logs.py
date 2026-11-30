from datetime import date, time, timedelta
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyLog, DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session, duty_date: date):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    session.add(a); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=duty_date, shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    session.add(ds); await session.commit()
    return r, a, ds


async def test_fill_log_today(client, session):
    r, a, ds = await _seed(session, date.today())
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal", "equipment_status": "正常",
        "handover": "无异常", "has_broadcast_incident": False,
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert resp.json()["conclusion"] == "normal"
    assert resp.json()["editable"] is True


async def test_non_owner_forbidden(client, session):
    r, a, ds = await _seed(session, date.today())
    other = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add(other); await session.commit()
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal",
    }, headers=_auth(other.id, Role.operator, r.id))
    assert resp.status_code == 403


async def test_historical_shift_window_closed(client, session):
    r, a, ds = await _seed(session, date.today() - timedelta(days=3))
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal",
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 409


async def test_safe_days_after_incident(client, session):
    r, a, ds = await _seed(session, date.today() - timedelta(days=10))
    session.add(DutyLog(duty_shift_id=ds.id, room_id=r.id, author_id=a.id,
                        conclusion="abnormal", has_broadcast_incident=True))
    await session.commit()
    resp = await client.get("/api/v1/duty-logs/safe-days", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    assert resp.json()["safe_days"] == 10
