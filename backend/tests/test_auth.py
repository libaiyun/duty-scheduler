from app.core.security import hash_password
from app.models import Person
from app.models.enums import PersonStatus, Role


async def _seed(session, **kw):
    p = Person(name="李强", username="liqiang", password_hash=hash_password("secret1"),
               role=kw.get("role", Role.operator), status=kw.get("status", PersonStatus.active))
    session.add(p)
    await session.flush()
    return p


async def test_login_success(client, session):
    await _seed(session)
    r = await client.post("/api/v1/auth/login", json={"username": "liqiang", "password": "secret1"})
    assert r.status_code == 200
    assert r.json()["access_token"]


async def test_login_wrong_password(client, session):
    await _seed(session)
    r = await client.post("/api/v1/auth/login", json={"username": "liqiang", "password": "bad"})
    assert r.status_code == 401


async def test_login_disabled(client, session):
    await _seed(session, status=PersonStatus.disabled)
    r = await client.post("/api/v1/auth/login", json={"username": "liqiang", "password": "secret1"})
    assert r.status_code == 403
