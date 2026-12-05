from datetime import date, time
from uuid import uuid4

from sqlalchemy import select

from app.models import (
    CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyShift,
    Person, Room, ShiftDefinition, Station,
)
from app.services.roster import active_version_for, expand_roster


async def test_active_version_picks_latest_effective(session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="李强"); session.add(p); await session.flush()
    tpl = CycleTemplate(room_id=r.id, name="t"); session.add(tpl); await session.flush()
    v1 = CycleTemplateVersion(template_id=tpl.id, version_number=1, parent_version_id=None,
                              effective_from=date(2026, 12, 1), cycle_days=1, is_draft=False)
    v2 = CycleTemplateVersion(template_id=tpl.id, version_number=2, parent_version_id=v1.id,
                              effective_from=date(2026, 12, 10), cycle_days=1, is_draft=False)
    session.add_all([v1, v2]); await session.flush()
    tpl.current_version_id = v2.id
    assert (await active_version_for(session, r.id, date(2026, 12, 5))).version_number == 1
    assert (await active_version_for(session, r.id, date(2026, 12, 15))).version_number == 2
    # 草稿不参与排班
    v3 = CycleTemplateVersion(template_id=tpl.id, version_number=3, parent_version_id=v2.id,
                              effective_from=date(2026, 12, 20), cycle_days=1, is_draft=True)
    session.add(v3); await session.flush()
    assert (await active_version_for(session, r.id, date(2026, 12, 25))).version_number == 2


async def test_expand_cycles_by_sequence_offset(session):
    st = Station(name=f"台B-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p1 = Person(room_id=r.id, name="李强"); p2 = Person(room_id=r.id, name="王芳")
    session.add_all([p1, p2]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, name="t"); session.add(tpl); await session.flush()
    v1 = CycleTemplateVersion(template_id=tpl.id, version_number=1, parent_version_id=None,
                              effective_from=date(2026, 12, 1), cycle_days=2, is_draft=False)
    session.add(v1); await session.flush()
    tpl.current_version_id = v1.id
    session.add_all([
        CycleTemplateSlot(version_id=v1.id, shift_def_id=sh.id, sequence_index=0, person_index=0, person_id=p1.id),
        CycleTemplateSlot(version_id=v1.id, shift_def_id=sh.id, sequence_index=1, person_index=0, person_id=p2.id),
    ])
    await session.flush()
    created = await expand_roster(session, r.id, date(2026, 12, 1), date(2026, 12, 4))
    assert created == 4
    rows = (await session.execute(
        select(DutyShift).where(DutyShift.room_id == r.id).order_by(DutyShift.duty_date, DutyShift.slot_index)
    )).scalars().all()
    assert [ds.actual_person_id for ds in rows] == [p1.id, p2.id, p1.id, p2.id]
    assert all(ds.template_version_id == v1.id for ds in rows)
