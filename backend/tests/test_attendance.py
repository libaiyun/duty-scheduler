import uuid
from datetime import date, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import DutyMark, DutyStatus, Role

YEAR, MONTH = 2026, 12


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台A-{uuid.uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.maintenance)
    d = Person(room_id=r.id, name="张主任", role=Role.director)
    session.add_all([a, b, d]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()

    def mk(day, person, actual=None, status=DutyStatus.scheduled, mark=DutyMark.none):
        return DutyShift(room_id=r.id, duty_date=date(YEAR, MONTH, day), shift_def_id=sh.id, slot_index=0,
                         shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                         original_person_id=person.id, actual_person_id=(actual or person).id,
                         status=status, mark=mark)

    session.add_all([
        mk(1, a),                                             # a 值班 1 次
        mk(2, a, status=DutyStatus.covered, actual=b, mark=DutyMark.cover),  # a 请假 1 次，b 顶班 1 次
        mk(3, a, actual=b, mark=DutyMark.substitute),          # b 代班 1 次
    ])
    await session.commit()
    return r, a, b, d


async def test_monthly_counts(client, session):
    r, a, b, d = await _seed(session)
    resp = await client.get(f"/api/v1/attendance/monthly?year={YEAR}&month={MONTH}",
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    rows = {row["person_id"]: row for row in resp.json()["rows"]}
    assert rows[a.id]["total_duty"] == 1
    assert rows[a.id]["leave_count"] == 1
    assert rows[b.id]["cover_count"] == 1
    assert rows[b.id]["substitute_count"] == 1
    assert rows[b.id]["total_duty"] == 2


async def test_person_detail_scoped(client, session):
    r, a, b, d = await _seed(session)
    resp = await client.get(f"/api/v1/attendance/person/{a.id}?year={YEAR}&month={MONTH}",
                            headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    kinds = [item["kind"] for item in resp.json()["items"]]
    assert kinds.count("duty") == 1 and kinds.count("leave") == 1
