from datetime import date, timedelta, time
from uuid import uuid4

from sqlalchemy import select

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station, SwapRequest
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add_all([a, b]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    d0 = date.today() + timedelta(days=2)
    sa = DutyShift(room_id=r.id, duty_date=d0, shift_def_id=sh.id, slot_index=0, shift_name="早班",
                   start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    sb = DutyShift(room_id=r.id, duty_date=d0 + timedelta(days=1), shift_def_id=sh.id, slot_index=1, shift_name="早班",
                   start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=b.id, actual_person_id=b.id)
    session.add_all([sa, sb]); await session.flush()
    return r, a, b, sa, sb


async def test_swap_confirm_effective(client, session):
    r, a, b, sa, sb = await _seed(session)
    await session.commit()
    resp = await client.post("/api/v1/swaps", json={
        "target_id": b.id, "pairs": [{"initiator_shift_id": sa.id, "target_shift_id": sb.id}],
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 201
    sid = resp.json()["id"]
    conf = await client.post(f"/api/v1/swaps/{sid}/confirm", headers=_auth(b.id, Role.operator, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"


async def _seed_multi(session):
    """a 有 2 个可换班次，b 有 2 个可换班次，便于构造 M:N 与重复 target。"""
    st = Station(name=f"台B-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="短波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add_all([a, b]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    base = date.today() + timedelta(days=3)

    def mk(d, pid, slot):
        return DutyShift(room_id=r.id, duty_date=d, shift_def_id=sh.id, slot_index=slot, shift_name="早班",
                         start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                         original_person_id=pid, actual_person_id=pid)

    a1 = mk(base, a.id, 0)
    a2 = mk(base + timedelta(days=1), a.id, 1)
    b1 = mk(base + timedelta(days=2), b.id, 2)
    b2 = mk(base + timedelta(days=3), b.id, 3)
    session.add_all([a1, a2, b1, b2]); await session.flush()
    return r, a, b, a1, a2, b1, b2


async def test_swap_rejects_duplicate_target(client, session):
    r, a, b, a1, a2, b1, _b2 = await _seed_multi(session)
    await session.commit()
    resp = await client.post("/api/v1/swaps", json={
        "target_id": b.id,
        "pairs": [
            {"initiator_shift_id": a1.id, "target_shift_id": b1.id},
            {"initiator_shift_id": a2.id, "target_shift_id": b1.id},
        ],
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "bad_pairs"
    rows = (await session.execute(
        select(SwapRequest).where(SwapRequest.initiator_id == a.id)
    )).scalars().all()
    assert rows == []


async def test_swap_equal_sets_ok(client, session):
    r, a, b, a1, a2, b1, b2 = await _seed_multi(session)
    await session.commit()
    resp = await client.post("/api/v1/swaps", json={
        "target_id": b.id,
        "pairs": [
            {"initiator_shift_id": a1.id, "target_shift_id": b1.id},
            {"initiator_shift_id": a2.id, "target_shift_id": b2.id},
        ],
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending"


async def test_swap_list_returns_shift_briefs(client, session):
    r, a, b, a1, a2, b1, b2 = await _seed_multi(session)
    await session.commit()
    created = await client.post("/api/v1/swaps", json={
        "target_id": b.id,
        "pairs": [
            {"initiator_shift_id": a1.id, "target_shift_id": b1.id},
            {"initiator_shift_id": a2.id, "target_shift_id": b2.id},
        ],
    }, headers=_auth(a.id, Role.operator, r.id))
    assert created.status_code == 201
    body = created.json()
    assert len(body["initiator_shifts"]) == 2
    assert len(body["target_shifts"]) == 2

    sid = body["id"]
    resp = await client.get("/api/v1/swaps", headers=_auth(b.id, Role.operator, r.id))
    assert resp.status_code == 200
    row = next(d for d in resp.json() if d["id"] == sid)

    assert [x["duty_date"] for x in row["initiator_shifts"]] == [
        a1.duty_date.isoformat(), a2.duty_date.isoformat(),
    ]
    assert [x["duty_date"] for x in row["target_shifts"]] == [
        b1.duty_date.isoformat(), b2.duty_date.isoformat(),
    ]
    assert row["initiator_shifts"][0]["shift_name"] == "早班"
    assert row["initiator_shifts"][0]["person_name"] == "李强"
    assert row["initiator_shifts"][0]["person_id"] == a.id
    assert row["target_shifts"][0]["person_name"] == "王芳"
    assert row["target_shifts"][0]["person_id"] == b.id
    assert row["initiator_shifts"][0]["start_time"] == "00:00:00"
