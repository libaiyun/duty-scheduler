from sqlalchemy import select

from app.core.security import create_access_token
from app.models import Person
from app.models.enums import Role
from app.seeds.demo import reset_demo


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _person_by_name(session, username: str) -> Person:
    return (await session.execute(
        select(Person).where(Person.username == username)
    )).scalar_one()


async def test_reset_demo_and_login(client, session):
    await reset_demo(session)
    await session.commit()
    admin = await _person_by_name(session, "admin")

    resp = await client.post("/api/v1/system/reset-demo", headers=_auth(admin.id, Role.admin, None))
    assert resp.status_code == 200
    login = await client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert login.status_code == 200
    assert login.json()["access_token"]


async def test_reset_demo_requires_admin(client, session):
    await reset_demo(session)
    await session.commit()
    director = await _person_by_name(session, "director")
    resp = await client.post("/api/v1/system/reset-demo",
                             headers=_auth(director.id, Role.director, director.room_id))
    assert resp.status_code == 403


async def test_miniapp_bind_and_login(client, session):
    await reset_demo(session)
    await session.commit()
    operator = await _person_by_name(session, "operator1")

    code = await client.post("/api/v1/auth/miniapp/bind-code",
                             headers=_auth(operator.id, Role.operator, operator.room_id))
    assert code.status_code == 200
    bound = await client.post("/api/v1/auth/miniapp/bind", json={"code": code.json()["code"]},
                              headers={"X-WX-OPENID": "openid-abc"})
    assert bound.status_code == 200
    assert bound.json()["status"] == "ok"

    login = await client.post("/api/v1/auth/miniapp/login", headers={"X-WX-OPENID": "openid-abc"})
    assert login.json()["person_id"] == operator.id

    unknown = await client.post("/api/v1/auth/miniapp/login", headers={"X-WX-OPENID": "nobody"})
    assert unknown.json()["status"] == "unbound"
