from datetime import date, timedelta, time
from uuid import uuid4

from sqlalchemy import select

from app.core.security import create_access_token
from app.models import DutyShift, LeaveEvent, Person, Room, ShiftDefinition, Station
from app.models.enums import Role
from app.services.leave import log_event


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
    resp = await client.post(
        f"/api/v1/leaves/{leave_id}/reject",
        json={"reason": "当天人手不足"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["reject_reason"] == "当天人手不足"


async def test_reject_reason_required(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.post(
        f"/api/v1/leaves/{lid}/reject",
        json={"reason": "   "},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 400


async def test_leave_list_aggregates_progress(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.get("/api/v1/leaves", headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    target = next(x for x in resp.json() if x["id"] == lid)
    assert target["person_name"] == "李强"
    assert target["total_shifts"] == 1
    assert target["covered_shifts"] == 0
    assert target["reject_reason"] is None


async def test_leave_detail_has_items_and_events(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.get(f"/api/v1/leaves/{lid}", headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"][0]["duty_shift_id"] == ds.id
    assert body["items"][0]["started"] is False
    assert body["items"][0]["coverage_status"] is None
    assert body["total_shifts"] == 1
    assert body["events"][0]["type"] == "submit"


async def _seed_with_director(session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    mt = Person(room_id=r.id, name="陈磊", role=Role.maintenance); session.add(mt); await session.flush()
    return r, op, d, mt, ds


async def test_withdraw_pending_then_agree(client, session):
    r, op, d, mt, ds = await _seed_with_director(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.status_code == 200

    req = await client.post(f"/api/v1/leaves/{lid}/withdraw",
                            headers=_auth(op.id, Role.operator, r.id))
    assert req.status_code == 200
    assert req.json()["status"] == "withdraw_pending"

    agree = await client.post(f"/api/v1/leaves/{lid}/withdraw/agree",
                              headers=_auth(d.id, Role.director, r.id))
    assert agree.status_code == 200
    assert agree.json()["status"] == "withdrawn"

    await session.refresh(ds)
    assert ds.status.value == "scheduled"
    assert ds.mark.value == "none"
    assert ds.leave_request_id is None


async def test_withdraw_cancel_restores_awaiting(client, session):
    r, op, d, mt, ds = await _seed_with_director(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    await client.post(f"/api/v1/leaves/{lid}/withdraw", headers=_auth(op.id, Role.operator, r.id))
    resp = await client.post(f"/api/v1/leaves/{lid}/withdraw/cancel",
                             headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    assert resp.json()["status"] == "awaiting_coverage"


async def test_roster_marks_pending_leave(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    start = (date.today() + timedelta(days=1)).isoformat()
    end = (date.today() + timedelta(days=7)).isoformat()
    roster = await client.get("/api/v1/roster", params={"date_from": start, "date_to": end},
                              headers=_auth(op.id, Role.operator, r.id))
    item = next(x for x in roster.json() if x["id"] == ds.id)
    assert item["leave_status"] == "pending"


async def test_unread_count(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    resp = await client.get("/api/v1/messages/unread-count",
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1


async def test_event_note_truncated(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    log_event(session, lid, "withdraw_agree", None, "未回退：" + "班次、" * 100)
    await session.commit()
    row = (await session.execute(
        select(LeaveEvent).where(LeaveEvent.leave_id == lid, LeaveEvent.type == "withdraw_agree")
    )).scalars().first()
    assert row is not None
    assert len(row.note) == 200


async def test_roster_marks_withdraw_pending(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    mt = Person(room_id=r.id, name="陈磊", role=Role.maintenance)
    session.add_all([d, mt]); await session.flush(); await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.json()["succeeded"]
    withdraw = await client.post(f"/api/v1/leaves/{lid}/withdraw",
                                 headers=_auth(op.id, Role.operator, r.id))
    assert withdraw.json()["status"] == "withdraw_pending"

    roster = await client.get("/api/v1/roster", params={
        "date_from": str(ds.duty_date), "date_to": str(ds.duty_date),
    }, headers=_auth(d.id, Role.director, r.id))
    item = next(x for x in roster.json() if x["id"] == ds.id)
    assert item["leave_status"] == "withdraw_pending"
    assert item["leave_id"] == lid
