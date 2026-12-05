from datetime import time
from uuid import uuid4

from app.core.security import create_access_token
from app.models import Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


def _seq(sh_id, op_id):
    return [{"shift_def_id": sh_id, "sequence": [{"persons": [op_id]}]}]


async def test_create_template_publishes_v1_and_blocks_duplicate(client, session):
    st = Station(name=f"台A-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.commit()
    headers = _auth(d.id, Role.director, r.id)
    body = {"name": "t", "effective_from": "2026-12-01", "shifts": _seq(sh.id, op.id)}
    r1 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r1.status_code == 201, r1.text
    assert r1.json()["current_version"]["version_number"] == 1
    assert r1.json()["has_draft"] is False
    # 一个机房只能有一个模板
    r2 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r2.status_code == 409


async def test_draft_publish_and_history_protection(client, session):
    st = Station(name=f"台B-{uuid4().hex[:8]}"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="调频"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="王导", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.commit()
    headers = _auth(d.id, Role.director, r.id)
    body = {"name": "t", "effective_from": "2026-12-01", "shifts": _seq(sh.id, op.id)}
    tpl = (await client.post("/api/v1/templates", json=body, headers=headers)).json()
    tid, v1 = tpl["id"], tpl["current_version_id"]

    d2 = await client.post(f"/api/v1/templates/{tid}/versions",
                           json={"effective_from": "2026-12-05", "shifts": _seq(sh.id, op.id)}, headers=headers)
    assert d2.status_code == 201
    assert d2.json()["version_number"] == 2 and d2.json()["is_draft"] is True
    vid = d2.json()["id"]

    # 已发布版本不可删
    assert (await client.delete(f"/api/v1/templates/{tid}/versions/{v1}", headers=headers)).status_code == 409
    # 发布草稿 v2
    pub = await client.post(f"/api/v1/templates/{tid}/versions/{vid}/publish?days=30", headers=headers)
    assert pub.status_code == 200, pub.text
    got = (await client.get("/api/v1/templates", headers=headers)).json()
    assert got["current_version"]["version_number"] == 2
    assert got["has_draft"] is False
