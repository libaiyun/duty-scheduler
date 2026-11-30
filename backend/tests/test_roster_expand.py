from datetime import date, time
from uuid import uuid4

from app.models import CycleTemplate, CycleTemplateSlot, Person, Room, ShiftDefinition, Station
from app.services.roster import compute_day_index, expand_roster


def test_day_index_formula():
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 1), 4) == 1
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 4), 4) == 4
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 5), 4) == 1


async def test_expand_creates_expected_shifts(session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="李强"); session.add(p); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, version=1, cycle_days=2, effective_from=date(2026, 12, 1))
    session.add(tpl); await session.flush()
    session.add(CycleTemplateSlot(template_id=tpl.id, day_index=1, shift_def_id=sh.id, person_id=p.id, slot_index=0))
    await session.flush()
    created = await expand_roster(session, r.id, date(2026, 12, 1), date(2026, 12, 4))
    assert created == 2  # 只有 day_index==1 的日子（12/1、12/3）
