from datetime import date, time
from uuid import uuid4

from sqlalchemy import update

from app.models import (
    CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyShift,
    Person, Room, ShiftDefinition, Station,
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
    tpl = CycleTemplate(room_id=r.id, name="t"); session.add(tpl); await session.flush()
    v1 = CycleTemplateVersion(template_id=tpl.id, version_number=1, parent_version_id=None,
                              effective_from=date(2026, 12, 1), cycle_days=1, is_draft=False)
    session.add(v1); await session.flush()
    tpl.current_version_id = v1.id
    session.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=sh.id,
                                  sequence_index=0, person_index=0, person_id=p1.id))
    await session.flush()
    return r, sh, v1, p1, p2


async def test_resort_updates_person_when_no_refs(session):
    r, sh, v1, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id)
    session.add(ds); await session.flush()
    # 改版本配方为 p2
    await session.execute(update(CycleTemplateSlot).where(CycleTemplateSlot.version_id == v1.id).values(person_id=p2.id))
    await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    await session.refresh(ds)
    assert conflicts == []
    assert ds.original_person_id == p2.id
    assert ds.template_version_id == v1.id


async def test_resort_marks_conflict_when_leave_pending(session):
    r, sh, v1, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id, status=DutyStatus.leave_pending)
    session.add(ds); await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    assert len(conflicts) == 1
    assert ds.status == DutyStatus.conflict


async def test_resort_sequence_follows_effective_from_not_start(session):
    st = Station(name=f"台B-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="调频"); session.add(r); await session.flush()
    p1 = Person(room_id=r.id, name="甲"); p2 = Person(room_id=r.id, name="乙")
    p3 = Person(room_id=r.id, name="丙")
    session.add_all([p1, p2, p3]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, name="t2"); session.add(tpl); await session.flush()
    v = CycleTemplateVersion(template_id=tpl.id, version_number=1, parent_version_id=None,
                             effective_from=date(2026, 12, 8), cycle_days=3, is_draft=False)
    session.add(v); await session.flush()
    tpl.current_version_id = v.id
    for seq, person in enumerate([p1, p2, p3]):
        session.add(CycleTemplateSlot(version_id=v.id, shift_def_id=sh.id,
                                      sequence_index=seq, person_index=0, person_id=person.id))
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 9), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id)
    session.add(ds); await session.flush()

    # 生效日 12/8 的第 0 组，12/9 应排第 1 组（而不是从重排起点 12/9 重新从第 0 组开始）
    conflicts = await resort_roster(session, r.id, date(2026, 12, 9), days=1)
    await session.refresh(ds)
    assert conflicts == []
    assert ds.original_person_id == p2.id

