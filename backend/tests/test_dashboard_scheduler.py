import uuid
from datetime import date, time, timedelta

from app.core.security import create_access_token
from app.jobs.scheduler import extend_all_rooms
from app.models import (
    CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyShift,
    Person, Room, ShiftDefinition, Station,
)
from app.models.enums import Role

SUFFIX = uuid.uuid4().hex[:8]


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_dashboard_returns_today_and_upcoming(client, session):
    st = Station(name=f"台A-{SUFFIX}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="李强", role=Role.operator)
    session.add(p); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    session.add(DutyShift(room_id=r.id, duty_date=date.today(), shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=p.id, actual_person_id=p.id))
    await session.commit()

    resp = await client.get("/api/v1/dashboard", headers=_auth(p.id, Role.operator, r.id))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["today_shifts"]) == 1
    assert body["my_upcoming"][0]["duty_shift_id"] == body["today_shifts"][0]["duty_shift_id"]
    assert body["pending"]["leaves"] == 0
    assert body["unread_messages"] == 0


async def test_extend_all_rooms_grows_window(session):
    st = Station(name=f"台B-{SUFFIX}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="调频"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="赵磊"); session.add(p); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="白班", start_time=time(8, 0), end_time=time(16, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, name="t"); session.add(tpl); await session.flush()
    v1 = CycleTemplateVersion(template_id=tpl.id, version_number=1, parent_version_id=None,
                              effective_from=date.today(), cycle_days=1, is_draft=False)
    session.add(v1); await session.flush()
    tpl.current_version_id = v1.id
    session.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=sh.id,
                                  sequence_index=0, person_index=0, person_id=p.id))
    await session.commit()

    total = await extend_all_rooms(session, date.today(), date.today() + timedelta(days=9))
    await session.commit()
    assert total == 10
