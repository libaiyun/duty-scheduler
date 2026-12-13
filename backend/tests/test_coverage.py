from datetime import date, timedelta, time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import DutyStatus, PersonStatus, Role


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


async def test_reject_blocked_after_shift_started(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    ds.duty_date = date.today() - timedelta(days=1)
    await session.commit()

    resp = await client.post(f"/api/v1/coverages/{cov_id}/reject",
                             headers=_auth(mt.id, Role.maintenance, r.id))
    assert resp.status_code == 409
    assert "班次已开始" in resp.json()["detail"]["message"]


async def test_reassign_updates_assigner(client, session):
    r, op, d, mt, ds = await _seed(session)
    d2 = Person(room_id=r.id, name="王主任", role=Role.director)
    session.add(d2); await session.flush(); await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    await client.post(f"/api/v1/coverages/{cov_id}/reject",
                      headers=_auth(mt.id, Role.maintenance, r.id))

    resp = await client.patch(f"/api/v1/coverages/{cov_id}/reassign", json={"assignee_id": mt.id},
                              headers=_auth(d2.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["assigned_by"] == d2.id


async def test_revoke_notifies_applicant(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    await client.post(f"/api/v1/coverages/{cov_id}/confirm",
                      headers=_auth(mt.id, Role.maintenance, r.id))
    await client.post(f"/api/v1/coverages/{cov_id}/revoke",
                      headers=_auth(d.id, Role.director, r.id))

    msgs = await client.get("/api/v1/messages", headers=_auth(op.id, Role.operator, r.id))
    assert any(m["title"] == "顶班已撤销" and m["ref_type"] == "leave" and m["ref_id"] == lid
               for m in msgs.json())


async def test_withdraw_agree_notifies_assignee(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.json()["succeeded"]
    await client.post(f"/api/v1/leaves/{lid}/withdraw", headers=_auth(op.id, Role.operator, r.id))
    agree = await client.post(f"/api/v1/leaves/{lid}/withdraw/agree",
                              headers=_auth(d.id, Role.director, r.id))
    assert agree.status_code == 200
    assert agree.json()["status"] == "withdrawn"

    msgs = await client.get("/api/v1/messages", headers=_auth(mt.id, Role.maintenance, r.id))
    assert any(m["type"] == "coverage_revoked" and "请假已撤回" in (m["content"] or "")
               for m in msgs.json())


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


async def test_reassign_revoked_coverage(client, session):
    r, op, d, mt, ds = await _seed(session)
    mt2 = Person(room_id=r.id, name="王强", role=Role.maintenance)
    session.add(mt2); await session.flush(); await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    await client.post(f"/api/v1/coverages/{cov_id}/confirm", headers=_auth(mt.id, Role.maintenance, r.id))
    revoked = await client.post(f"/api/v1/coverages/{cov_id}/revoke", headers=_auth(d.id, Role.director, r.id))
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    resp = await client.patch(f"/api/v1/coverages/{cov_id}/reassign", json={"assignee_id": mt2.id},
                              headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["id"] == cov_id
    assert resp.json()["status"] == "pending"
    assert resp.json()["assignee_id"] == mt2.id


async def test_reassign_blocked_while_withdraw_pending(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    req = await client.post(f"/api/v1/leaves/{lid}/withdraw", headers=_auth(op.id, Role.operator, r.id))
    assert req.json()["status"] == "withdraw_pending"

    resp = await client.patch(f"/api/v1/coverages/{cov_id}/reassign", json={"assignee_id": mt.id},
                              headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 409
    assert "撤回申请处理中" in resp.json()["detail"]["message"]


async def test_assign_rejects_invalid_candidate(client, session):
    r, op, d, mt, ds = await _seed(session)
    st2 = Station(name=f"台B-{uuid4().hex[:8]}"); session.add(st2); await session.flush()
    r2 = Room(station_id=st2.id, name="短波"); session.add(r2); await session.flush()
    outsider = Person(room_id=r2.id, name="外机房", role=Role.maintenance, status=PersonStatus.active)
    session.add(outsider); await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]

    for pid, keyword in ((outsider.id, "本机房"), (op.id, "本机房")):
        resp = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
            "assignments": [{"duty_shift_id": ds.id, "assignee_id": pid}],
        }, headers=_auth(d.id, Role.director, r.id))
        assert resp.status_code == 200
        assert resp.json()["succeeded"] == []
        assert keyword in resp.json()["failed"][0]["reason"]

async def _effective_coverage(client, session, r, op, d, mt, ds):
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    conf = await client.post(f"/api/v1/coverages/{cov_id}/confirm",
                             headers=_auth(mt.id, Role.maintenance, r.id))
    assert conf.json()["status"] == "effective"
    return lid, cov_id


async def test_reassign_effective_coverage(client, session):
    r, op, d, mt, ds = await _seed(session)
    mt2 = Person(room_id=r.id, name="王强", role=Role.maintenance)
    session.add(mt2); await session.flush(); await session.commit()
    lid, cov_id = await _effective_coverage(client, session, r, op, d, mt, ds)

    leaves = await client.get("/api/v1/leaves", headers=_auth(d.id, Role.director, r.id))
    assert next(x for x in leaves.json() if x["id"] == lid)["status"] == "approved"

    cands = await client.get(f"/api/v1/leaves/{lid}/coverage-candidates",
                             headers=_auth(d.id, Role.director, r.id))
    group = next(g for g in cands.json() if g["duty_shift_id"] == ds.id)
    ids = [c["person_id"] for c in group["candidates"]]
    assert mt.id not in ids
    assert mt2.id in ids

    resp = await client.patch(f"/api/v1/coverages/{cov_id}/reassign", json={"assignee_id": mt2.id},
                              headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "pending"
    assert body["assignee_id"] == mt2.id
    assert body["forced"] is False

    await session.refresh(ds)
    assert ds.status == DutyStatus.leave_pending
    assert ds.actual_person_id == op.id
    assert ds.coverage_id is None

    leaves = await client.get("/api/v1/leaves", headers=_auth(d.id, Role.director, r.id))
    assert next(x for x in leaves.json() if x["id"] == lid)["status"] == "awaiting_coverage"

    msgs = await client.get("/api/v1/messages", headers=_auth(mt.id, Role.maintenance, r.id))
    assert any(m["type"] == "coverage_revoked" and m["title"] == "顶班已改派" for m in msgs.json())

    detail = await client.get(f"/api/v1/leaves/{lid}", headers=_auth(d.id, Role.director, r.id))
    assert any("原 陈磊" in (e.get("note") or "") for e in detail.json()["events"])


async def test_reassign_effective_to_same_person_rejected(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    lid, cov_id = await _effective_coverage(client, session, r, op, d, mt, ds)

    resp = await client.patch(f"/api/v1/coverages/{cov_id}/reassign", json={"assignee_id": mt.id},
                              headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 400
    assert "不能与原顶班人相同" in resp.json()["detail"]["message"]

    await session.refresh(ds)
    assert ds.status == DutyStatus.covered
    leaves = await client.get("/api/v1/leaves", headers=_auth(d.id, Role.director, r.id))
    assert next(x for x in leaves.json() if x["id"] == lid)["status"] == "approved"
