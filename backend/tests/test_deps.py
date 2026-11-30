import pytest

from app.core.errors import AppError
from app.core.scope import ensure_room_access, resolve_room
from app.models import Person
from app.models.enums import Role


def _p(role: Role, room_id: int | None) -> Person:
    return Person(role=role, room_id=room_id, name="x")


def test_operator_cannot_cross_room():
    with pytest.raises(AppError):
        ensure_room_access(_p(Role.operator, 1), 2)


def test_admin_cross_room_ok():
    ensure_room_access(_p(Role.admin, None), 2)


def test_operator_resolve_forced_to_own_room():
    assert resolve_room(_p(Role.operator, 1), None) == 1


def test_admin_resolve_none():
    assert resolve_room(_p(Role.admin, None), None) is None
