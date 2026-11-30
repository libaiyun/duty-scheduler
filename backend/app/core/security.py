from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings


def hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()


def verify_password(raw: str, hashed: str) -> bool:
    return bcrypt.checkpw(raw.encode(), hashed.encode())


def _encode(payload: dict, minutes: int | None = None, days: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    if minutes is not None:
        exp = now + timedelta(minutes=minutes)
    else:
        exp = now + timedelta(days=days or 0)
    body = {**payload, "exp": exp}
    return jwt.encode(body, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(person_id: int, role: str, room_id: int | None) -> str:
    return _encode({"sub": str(person_id), "role": role, "room_id": room_id, "type": "access"},
                   minutes=settings.jwt_access_minutes)


def create_refresh_token(person_id: int) -> str:
    return _encode({"sub": str(person_id), "type": "refresh"}, days=settings.jwt_refresh_days)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
