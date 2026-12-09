import uuid
from datetime import date, time

from sqlalchemy import select

from app.core.security import create_access_token
from app.models import (
    CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, DutyShift, Person, Room, ShiftDefinition, Station,
)
from app.models.enums import Role
from app.services.person_username import generate_unique_username


def _auth(pid, role, room_id=None):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _room(session, name="中波机房"):
    st = Station(name=f"台{name}-{uuid.uuid4().hex[:6]}")
    session.add(st)
    await session.flush()
    r = Room(station_id=st.id, name=name)
    session.add(r)
    await session.flush()
    return r


async def test_director_create_forced_to_own_room(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.post(
        "/api/v1/persons",
        json={"room_id": 9999, "name": "李强", "role": "operator", "username": "liqiang", "password": "secret1"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 201
    assert resp.json()["room_id"] == r.id


async def test_director_cannot_disable_self(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.post(f"/api/v1/persons/{d.id}/disable", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 403


async def test_director_cannot_create_admin(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.post(
        "/api/v1/persons",
        json={"name": "越权", "role": "admin", "username": "hack", "password": "secret1"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 403


async def test_generate_username_from_pinyin(client, session):
    assert (await generate_unique_username(session, "张三")) == "zhangsan"


async def test_generate_username_dedup(client, session):
    session.add(Person(name="张三", role=Role.operator, username="zhangsan"))
    await session.commit()
    assert (await generate_unique_username(session, "张三")) == "zhangsan2"


async def test_create_person_defaults(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.post(
        "/api/v1/persons",
        json={"name": "张三", "role": "operator"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["username"] == "zhangsan"
    assert body["room_id"] == r.id
    assert body["employee_no"].startswith("EMP")


async def test_create_person_default_password_works(client, session):
    r = await _room(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    await client.post(
        "/api/v1/persons",
        json={"name": "李四", "role": "operator"},
        headers=_auth(d.id, Role.director, r.id),
    )
    login = await client.post("/api/v1/auth/login", json={"username": "lisi", "password": "123456"})
    assert login.status_code == 200


async def test_director_list_rooms_only_own(client, session):
    r = await _room(session, "A机房")
    await _room(session, "B机房")
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    session.add(d)
    await session.commit()
    resp = await client.get("/api/v1/rooms", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1 and rows[0]["id"] == r.id


async def test_delete_person_referenced_only_by_template_slot(client, session):
    r = await _room(session, "删除测试机房")
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    m = Person(room_id=r.id, name="陈静", role=Role.maintenance)
    session.add_all([d, m])
    await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="中班", start_time=time(8, 0), end_time=time(16, 0))
    session.add(sh)
    await session.flush()
    tpl = CycleTemplate(room_id=r.id, name="t", created_by=m.id)
    session.add(tpl)
    await session.flush()
    v = CycleTemplateVersion(template_id=tpl.id, version_number=1, effective_from=date(2026, 12, 1),
                             cycle_days=1, is_draft=False, created_by=m.id)
    session.add(v)
    await session.flush()
    session.add(CycleTemplateSlot(version_id=v.id, shift_def_id=sh.id,
                                  sequence_index=0, person_index=0, person_id=m.id))
    await session.commit()

    resp = await client.delete(f"/api/v1/persons/{m.id}", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 204

    slots = (await session.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.person_id == m.id)
    )).scalars().all()
    assert slots == []
    await session.refresh(v)
    assert v.created_by is None
    assert (await session.execute(select(Person).where(Person.id == m.id))).scalars().first() is None


async def test_delete_person_with_shifts_blocked(client, session):
    r = await _room(session, "删班测试机房")
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    op = Person(room_id=r.id, name="李强", role=Role.operator)
    session.add_all([d, op])
    await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0))
    session.add(sh)
    await session.flush()
    session.add(DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                          original_person_id=op.id, actual_person_id=op.id))
    await session.commit()

    resp = await client.delete(f"/api/v1/persons/{op.id}", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "person_in_use"
    assert (await session.execute(select(Person).where(Person.id == op.id))).scalars().first() is not None

