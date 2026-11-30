from datetime import date, time
from uuid import uuid4

from app.models import (
    CycleTemplate, CycleTemplateSlot, DutyShift, Person, Room, ShiftDefinition, Station,
)
from app.models.enums import DutyStatus
from app.services.resort import resort_roster


async def _setup(session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p1 = Person(room_id=r.id, name="李强"); p2 = Person(room_id=r.id, name="王芳")
    session.add_all([p1, p2]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, version=1, cycle_days=1, effective_from=date(2026, 12, 1))
    session.add(tpl); await session.flush()
    session.add(CycleTemplateSlot(template_id=tpl.id, day_index=1, shift_def_id=sh.id, person_id=p1.id, slot_index=0))
    await session.flush()
    return r, sh, p1, p2


async def test_resort_updates_person_when_no_refs(session):
    r, sh, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id)
    session.add(ds); await session.flush()
    # 改模板为 p2
    from sqlalchemy import update
    await session.execute(update(CycleTemplateSlot).where(CycleTemplateSlot.shift_def_id == sh.id).values(person_id=p2.id))
    await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    await session.refresh(ds)
    assert conflicts == []
    assert ds.original_person_id == p2.id


async def test_resort_marks_conflict_when_leave_pending(session):
    r, sh, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id, status=DutyStatus.leave_pending)
    session.add(ds); await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    assert len(conflicts) == 1
    assert ds.status == DutyStatus.conflict
