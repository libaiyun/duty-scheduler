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
    op = Person(room_id=r.id, name="李强", role=Role.operator)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    mt = Person(room_id=r.id, name="陈磊", role=Role.maintenance)
    session.add_all([op, d, mt]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=3), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=op.id, actual_person_id=op.id)
    session.add(ds); await session.flush()
    return r, op, d, mt, ds


async def _make_leave(client, r, op, ds):
    return await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))


async def test_full_coverage_flow(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.status_code == 200
    assert len(assign.json()["succeeded"]) == 1
    cov_id = assign.json()["succeeded"][0]
    conf = await client.post(f"/api/v1/coverages/{cov_id}/confirm", headers=_auth(mt.id, Role.maintenance, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"

    mine = await client.get("/api/v1/coverages/mine", headers=_auth(mt.id, Role.maintenance, r.id))
    assert mine.status_code == 200
    assert mine.json()[0]["id"] == cov_id

    covs = await client.get(f"/api/v1/leaves/{lid}/coverages", headers=_auth(d.id, Role.director, r.id))
    assert covs.status_code == 200
    assert covs.json()[0]["status"] == "effective"

    leaves = await client.get("/api/v1/leaves", headers=_auth(d.id, Role.director, r.id))
    target = next(x for x in leaves.json() if x["id"] == lid)
    assert target["status"] == "approved"


async def test_coverage_out_has_shift_and_leave_info(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    mine = await client.get("/api/v1/coverages/mine", headers=_auth(mt.id, Role.maintenance, r.id))
    item = mine.json()[0]
    assert item["id"] == cov_id
    assert item["duty_date"] == str(ds.duty_date)
    assert item["shift_name"] == "早班"
    assert item["leave_person_name"] == "李强"
    assert item["leave_type"] == "事假"


async def test_reassign_reuses_rejected_row(client, session):
    r, op, d, mt, ds = await _seed(session)
    mt2 = Person(room_id=r.id, name="王强", role=Role.maintenance)
    session.add(mt2); await session.flush(); await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    await client.post(f"/api/v1/coverages/{cov_id}/reject", headers=_auth(mt.id, Role.maintenance, r.id))
    again = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt2.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert again.status_code == 200
    assert again.json()["succeeded"] == [cov_id]
