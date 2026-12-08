import uuid

from app.core.security import create_access_token
from app.models import Person, Room, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _director(session):
    st = Station(name=f"台A-{uuid.uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.commit()
    return r, d


async def _create(client, room, director, name, start, end, count=2):
    return await client.post("/api/v1/shifts", json={
        "name": name, "start_time": start, "end_time": end, "required_count": count,
    }, headers=_auth(director.id, Role.director, room.id))


async def test_director_creates_shift_in_own_room(client, session):
    st = Station(name=f"台A-{uuid.uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.commit()
    resp = await client.post("/api/v1/shifts", json={
        "name": "早班", "start_time": "00:00:00", "end_time": "08:00:00", "required_count": 2,
    }, headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 201
    assert resp.json()["room_id"] == r.id


async def test_duplicate_name_rejected(client, session):
    r, d = await _director(session)
    assert (await _create(client, r, d, "早班", "00:00:00", "08:00:00")).status_code == 201
    resp = await _create(client, r, d, "早班", "08:00:00", "16:00:00")
    assert resp.status_code == 409
    assert "同名" in resp.json()["detail"]


async def test_overlapping_time_rejected(client, session):
    r, d = await _director(session)
    assert (await _create(client, r, d, "早班", "00:00:00", "08:00:00")).status_code == 201
    resp = await _create(client, r, d, "重叠班", "07:00:00", "09:00:00")
    assert resp.status_code == 409
    assert "重叠" in resp.json()["detail"]


async def test_cross_day_overlap_rejected(client, session):
    r, d = await _director(session)
    assert (await _create(client, r, d, "晚班", "16:00:00", "00:00:00")).status_code == 201
    resp = await _create(client, r, d, "夜班", "23:00:00", "06:00:00")
    assert resp.status_code == 409
    assert "重叠" in resp.json()["detail"]


async def test_update_shift_allows_own_time_range(client, session):
    r, d = await _director(session)
    created = await _create(client, r, d, "早班", "00:00:00", "08:00:00")
    sid = created.json()["id"]
    resp = await client.patch(f"/api/v1/shifts/{sid}", json={
        "name": "早班", "start_time": "00:00:00", "end_time": "08:00:00", "required_count": 3,
    }, headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["required_count"] == 3


async def test_update_shift_rejects_overlap(client, session):
    r, d = await _director(session)
    await _create(client, r, d, "早班", "00:00:00", "08:00:00")
    mid = await _create(client, r, d, "中班", "08:00:00", "16:00:00")
    sid = mid.json()["id"]
    resp = await client.patch(f"/api/v1/shifts/{sid}", json={
        "name": "中班", "start_time": "07:00:00", "end_time": "09:00:00", "required_count": 2,
    }, headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 409
    assert "重叠" in resp.json()["detail"]
