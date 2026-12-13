import uuid
from datetime import date, timedelta

from app.core.security import create_access_token
from app.models import LeaveRequest, Person, Room, Station
from app.models.enums import LeaveStatus, Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台A-{uuid.uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    d = Person(room_id=r.id, name="张主任", role=Role.director)
    session.add_all([a, d]); await session.flush()
    lv = LeaveRequest(room_id=r.id, person_id=a.id, leave_type="事假", reason="家事",
                      date_from=date.today() + timedelta(days=1),
                      date_to=date.today() + timedelta(days=1), status=LeaveStatus.pending)
    session.add(lv); await session.commit()
    return r, a, d, lv


async def test_reject_creates_message_and_audit(client, session):
    r, a, d, lv = await _seed(session)
    resp = await client.post(f"/api/v1/leaves/{lv.id}/reject",
                             json={"reason": "当天人手不足"},
                             headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200

    msgs = await client.get("/api/v1/messages", headers=_auth(a.id, Role.operator, r.id))
    assert msgs.status_code == 200
    assert any(m["title"] == "请假被驳回" for m in msgs.json())

    logs = await client.get("/api/v1/audit-logs?action=leave.reject",
                            headers=_auth(d.id, Role.director, r.id))
    assert logs.status_code == 200
    assert len(logs.json()) == 1
    assert logs.json()[0]["target_id"] == lv.id


async def test_operator_cannot_read_audit(client, session):
    r, a, d, lv = await _seed(session)
    resp = await client.get("/api/v1/audit-logs", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 403


async def test_read_all_messages(client, session):
    r, a, d, lv = await _seed(session)
    await client.post(f"/api/v1/leaves/{lv.id}/reject",
                      json={"reason": "当天人手不足"},
                      headers=_auth(d.id, Role.director, r.id))
    resp = await client.post("/api/v1/messages/read-all", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    unread = await client.get("/api/v1/messages?unread_only=true",
                              headers=_auth(a.id, Role.operator, r.id))
    assert unread.json() == []
