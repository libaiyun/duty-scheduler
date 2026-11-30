import uuid
from datetime import date

from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import DutyStatus


async def test_create_person_and_duty(session):
    st = Station(name=f"重庆广播发射台-{uuid.uuid4().hex[:8]}")
    session.add(st)
    await session.flush()
    room = Room(station_id=st.id, name="中波机房")
    session.add(room)
    await session.flush()
    p = Person(room_id=room.id, name="李强", username="liqiang")
    session.add(p)
    await session.flush()
    from datetime import time
    sd = ShiftDefinition(
        room_id=room.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=2,
    )
    session.add(sd)
    await session.flush()
    d = DutyShift(
        room_id=room.id, duty_date=date(2026, 12, 1), shift_def_id=sd.id, slot_index=0,
        shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=2,
        original_person_id=p.id, actual_person_id=p.id,
    )
    session.add(d)
    await session.flush()
    assert d.status == DutyStatus.scheduled
