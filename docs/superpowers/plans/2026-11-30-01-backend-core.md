# 值班管理系统 · 后端核心 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: 使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务执行。步骤用 `- [ ]` 复选框跟踪。

**Goal:** 交付可运行的 FastAPI 后端，覆盖认证、组织与人员、班次与模板、排班展开与重排、请假/顶班/换班/代班四类状态机、值班日志、考勤、消息与审计。

**Architecture:** 三层（api → services → models）。所有写操作在单事务内对排班行加锁；业务规则集中在 `services/`，路由只做校验与编排。时间戳存 UTC，业务日期按 Asia/Shanghai。

**Tech Stack:** Python 3.11 · FastAPI · SQLAlchemy 2.0 async · asyncpg · Alembic · PyJWT · bcrypt · pydantic-settings · APScheduler · pytest · pytest-asyncio · httpx。

---

## 约定

- 项目根 `C:\Users\11030\Documents\Trae-CN\temp_20261130_01`，后端目录 `backend/`。
- 统一响应：成功直接返回资源/列表；错误 `{"error": {"code": str, "message": str}}`，HTTP 状态码语义化。
- 运行测试需一个 PostgreSQL 测试库；`TEST_DATABASE_URL` 指向它（见 Task 1）。
- 所有命令在 `backend/` 目录执行。

---

## Task 1: 项目骨架、配置、数据库会话、健康检查

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/__init__.py`
- Create: `backend/app/core/config.py`
- Create: `backend/app/core/errors.py`
- Create: `backend/app/db/session.py`
- Create: `backend/app/db/base.py`
- Create: `backend/app/main.py`
- Create: `backend/tests/conftest.py`
- Test: `backend/tests/test_health.py`

- [ ] **Step 1: 写 pyproject.toml**

```toml
[project]
name = "duty-backend"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "fastapi>=0.110",
  "uvicorn[standard]>=0.29",
  "sqlalchemy[asyncio]>=2.0.30",
  "asyncpg>=0.29",
  "alembic>=1.13",
  "pydantic>=2.7",
  "pydantic-settings>=2.2",
  "PyJWT>=2.8",
  "bcrypt>=4.1",
  "apscheduler>=3.10",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "httpx>=0.27", "aiosqlite>=0.20"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.setuptools.packages.find]
include = ["app*"]
```

- [ ] **Step 2: 写配置**

`backend/app/core/config.py`
```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://duty:duty@localhost:5432/duty"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_minutes: int = 120
    jwt_refresh_days: int = 14
    tz: str = "Asia/Shanghai"
    wx_appid: str = ""
    wx_appsecret: str = ""
    anyservice_service_name: str = "duty-scheduler"


settings = Settings()
```

- [ ] **Step 3: 写错误类型**

`backend/app/core/errors.py`
```python
from fastapi import HTTPException, status


class AppError(HTTPException):
    def __init__(self, code: str, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail={"code": code, "message": message})


def forbidden(message: str = "无权访问") -> AppError:
    return AppError("forbidden", message, status.HTTP_403_FORBIDDEN)


def not_found(message: str = "资源不存在") -> AppError:
    return AppError("not_found", message, status.HTTP_404_NOT_FOUND)


def conflict(message: str) -> AppError:
    return AppError("conflict", message, status.HTTP_409_CONFLICT)


def bad_request(message: str) -> AppError:
    return AppError("bad_request", message, status.HTTP_400_BAD_REQUEST)
```

- [ ] **Step 4: 写数据库基类与会话**

`backend/app/db/base.py`
```python
from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
```

`backend/app/db/session.py`
```python
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
```

- [ ] **Step 5: 写应用入口与健康检查**

`backend/app/main.py`
```python
from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(title="值班管理系统 API", version="0.1.0")


@app.get("/api/v1/health")
async def health() -> dict:
    return {"status": "ok", "service": settings.anyservice_service_name}
```

- [ ] **Step 6: 写测试基建**

`backend/tests/conftest.py`
```python
import os

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_session
from app.main import app

TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "postgresql+asyncpg://duty:duty@localhost:5433/duty_test")

test_engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
TestSession = async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _schema():
    # 导入所有模型，确保 Base.metadata 完整
    import app.models  # noqa: F401

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    async with TestSession() as s:
        yield s


@pytest_asyncio.fixture
async def client(session):
    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
```

`backend/tests/test_health.py`
```python
async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
```

- [ ] **Step 7: 安装依赖并跑测试（应通过）**

Run:
```bash
cd backend
python -m venv .venv
. .venv/Scripts/activate
pip install -e ".[dev]"
# 准备测试库（一次性）
docker run -d --name duty-test-db -e POSTGRES_USER=duty -e POSTGRES_PASSWORD=duty -e POSTGRES_DB=duty_test -p 5433:5432 postgres:16
pytest tests/test_health.py -v
```
Expected: `1 passed`。

- [ ] **Step 8: Commit**

```bash
git init && git add backend && git commit -m "chore(backend): scaffold fastapi project with health check"
```

---

## Task 2: 全部数据模型与枚举

**Files:**
- Create: `backend/app/models/__init__.py`
- Create: `backend/app/models/enums.py`
- Create: `backend/app/models/entities.py`
- Test: `backend/tests/test_models.py`

- [ ] **Step 1: 写枚举**

`backend/app/models/enums.py`
```python
import enum


class Role(str, enum.Enum):
    operator = "operator"
    maintenance = "maintenance"
    director = "director"
    admin = "admin"


class PersonStatus(str, enum.Enum):
    active = "active"
    disabled = "disabled"


class ShiftDefStatus(str, enum.Enum):
    active = "active"
    disabled = "disabled"


class TemplateStatus(str, enum.Enum):
    active = "active"
    archived = "archived"


class DutyStatus(str, enum.Enum):
    scheduled = "scheduled"
    leave_pending = "leave_pending"
    covered = "covered"
    conflict = "conflict"


class DutyMark(str, enum.Enum):
    none = "none"
    swap = "swap"
    cover = "cover"
    substitute = "substitute"


class LeaveStatus(str, enum.Enum):
    pending = "pending"
    awaiting_coverage = "awaiting_coverage"
    approved = "approved"
    rejected = "rejected"
    withdrawn = "withdrawn"
    voided = "voided"


class CoverageStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    revoked = "revoked"


class SwapStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    director_rejected = "director_rejected"
    cancelled = "cancelled"


class SubstituteStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    cancelled = "cancelled"


class LogConclusion(str, enum.Enum):
    normal = "normal"
    abnormal = "abnormal"
```

- [ ] **Step 2: 写实体模型**

`backend/app/models/entities.py`
```python
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean, Date, DateTime, Enum as SAEnum, ForeignKey, Integer, JSON, String, Text, Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import (
    CoverageStatus, DutyMark, DutyStatus, LeaveStatus, LogConclusion, PersonStatus, Role,
    ShiftDefStatus, SubstituteStatus, SwapStatus, TemplateStatus,
)


class Station(Base, TimestampMixin):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="active")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="active")


class Person(Base, TimestampMixin):
    __tablename__ = "persons"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(50))
    employee_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    role: Mapped[Role] = mapped_column(SAEnum(Role), default=Role.operator)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[PersonStatus] = mapped_column(SAEnum(PersonStatus), default=PersonStatus.active)
    username: Mapped[str | None] = mapped_column(String(50), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    openid: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)


class ShiftDefinition(Base, TimestampMixin):
    __tablename__ = "shift_definitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    name: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    required_count: Mapped[int] = mapped_column(Integer, default=1)
    color: Mapped[str] = mapped_column(String(20), default="#409eff")
    status: Mapped[ShiftDefStatus] = mapped_column(SAEnum(ShiftDefStatus), default=ShiftDefStatus.active)


class CycleTemplate(Base, TimestampMixin):
    __tablename__ = "cycle_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    cycle_days: Mapped[int] = mapped_column(Integer)
    effective_from: Mapped[date] = mapped_column(Date)
    status: Mapped[TemplateStatus] = mapped_column(SAEnum(TemplateStatus), default=TemplateStatus.active)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)


class CycleTemplateSlot(Base):
    __tablename__ = "cycle_template_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("cycle_templates.id"))
    day_index: Mapped[int] = mapped_column(Integer)
    shift_def_id: Mapped[int] = mapped_column(ForeignKey("shift_definitions.id"))
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    slot_index: Mapped[int] = mapped_column(Integer, default=0)


class DutyShift(Base, TimestampMixin):
    __tablename__ = "duty_shifts"
    __table_args__ = (
        UniqueConstraint("room_id", "duty_date", "shift_def_id", "slot_index", name="uq_duty_slot"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    duty_date: Mapped[date] = mapped_column(Date, index=True)
    shift_def_id: Mapped[int] = mapped_column(ForeignKey("shift_definitions.id"))
    slot_index: Mapped[int] = mapped_column(Integer, default=0)
    shift_name: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    required_count: Mapped[int] = mapped_column(Integer, default=1)
    color: Mapped[str] = mapped_column(String(20), default="#409eff")
    template_id: Mapped[int | None] = mapped_column(ForeignKey("cycle_templates.id"), nullable=True)
    original_person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    actual_person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    status: Mapped[DutyStatus] = mapped_column(SAEnum(DutyStatus), default=DutyStatus.scheduled)
    mark: Mapped[DutyMark] = mapped_column(SAEnum(DutyMark), default=DutyMark.none)
    leave_request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"), nullable=True)
    coverage_id: Mapped[int | None] = mapped_column(ForeignKey("coverages.id"), nullable=True)
    swap_request_id: Mapped[int | None] = mapped_column(ForeignKey("swap_requests.id"), nullable=True)
    substitute_request_id: Mapped[int | None] = mapped_column(ForeignKey("substitute_requests.id"), nullable=True)
    conflict_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class LeaveRequest(Base, TimestampMixin):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    leave_type: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(Text)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    status: Mapped[LeaveStatus] = mapped_column(SAEnum(LeaveStatus), default=LeaveStatus.pending)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LeaveRequestItem(Base):
    __tablename__ = "leave_request_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))


class Coverage(Base, TimestampMixin):
    __tablename__ = "coverages"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    assignee_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    assigned_by: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    forced: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[CoverageStatus] = mapped_column(SAEnum(CoverageStatus), default=CoverageStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SwapRequest(Base, TimestampMixin):
    __tablename__ = "swap_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    initiator_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    status: Mapped[SwapStatus] = mapped_column(SAEnum(SwapStatus), default=SwapStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SwapItem(Base):
    __tablename__ = "swap_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    swap_request_id: Mapped[int] = mapped_column(ForeignKey("swap_requests.id"), index=True)
    initiator_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    target_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))


class SubstituteRequest(Base, TimestampMixin):
    __tablename__ = "substitute_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    requester_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    substitute_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    status: Mapped[SubstituteStatus] = mapped_column(SAEnum(SubstituteStatus), default=SubstituteStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DutyLog(Base, TimestampMixin):
    __tablename__ = "duty_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"), unique=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    conclusion: Mapped[LogConclusion] = mapped_column(SAEnum(LogConclusion))
    equipment_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    issues_handling: Mapped[str | None] = mapped_column(Text, nullable=True)
    handover: Mapped[str | None] = mapped_column(Text, nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    has_broadcast_incident: Mapped[bool] = mapped_column(Boolean, default=False)


class Message(Base, TimestampMixin):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    ref_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=__import__("sqlalchemy").func.now())


class Holiday(Base):
    __tablename__ = "holidays"
    id: Mapped[int] = mapped_column(primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True)
    name: Mapped[str] = mapped_column(String(50))
    type: Mapped[str] = mapped_column(String(20), default="holiday")


class MiniappBindCode(Base):
    __tablename__ = "miniapp_bind_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"), index=True)
    code: Mapped[str] = mapped_column(String(6), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
```

- [ ] **Step 3: 写 models 包导出**

`backend/app/models/__init__.py`
```python
from app.models.entities import (
    AuditLog, Coverage, CycleTemplate, CycleTemplateSlot, DutyLog, DutyShift, Holiday,
    LeaveRequest, LeaveRequestItem, Message, MiniappBindCode, Person, Room, ShiftDefinition,
    Station, SubstituteRequest, SwapItem, SwapRequest,
)

__all__ = [
    "Station", "Room", "Person", "ShiftDefinition", "CycleTemplate", "CycleTemplateSlot",
    "DutyShift", "LeaveRequest", "LeaveRequestItem", "Coverage", "SwapRequest", "SwapItem",
    "SubstituteRequest", "DutyLog", "Message", "AuditLog", "Holiday", "MiniappBindCode",
]
```

- [ ] **Step 4: 写模型冒烟测试**

`backend/tests/test_models.py`
```python
from datetime import date

from app.models import DutyShift, Person, Room, Station
from app.models.enums import DutyStatus


async def test_create_person_and_duty(session):
    st = Station(name="重庆广播发射台")
    session.add(st)
    await session.flush()
    room = Room(station_id=st.id, name="中波机房")
    session.add(room)
    await session.flush()
    p = Person(room_id=room.id, name="李强", username="liqiang")
    session.add(p)
    await session.flush()
    from datetime import time
    d = DutyShift(
        room_id=room.id, duty_date=date(2026, 12, 1), shift_def_id=p.id, slot_index=0,
        shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=2,
        original_person_id=p.id, actual_person_id=p.id,
    )
    session.add(d)
    await session.flush()
    assert d.status == DutyStatus.scheduled
```

- [ ] **Step 5: 跑测试**

Run: `pytest tests/test_models.py -v`
Expected: `1 passed`。

- [ ] **Step 6: Commit**

```bash
git add backend/app/models backend/tests/test_models.py
git commit -m "feat(backend): add all entity models and enums"
```

---

## Task 3: 密码哈希、JWT 与账号密码登录

**Files:**
- Create: `backend/app/core/security.py`
- Create: `backend/app/schemas/auth.py`
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/v1/__init__.py`
- Create: `backend/app/api/v1/auth.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: 写安全工具**

`backend/app/core/security.py`
```python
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
```

- [ ] **Step 2: 写出入参模型**

`backend/app/schemas/auth.py`
```python
from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6)
```

- [ ] **Step 3: 写认证路由**

`backend/app/api/v1/auth.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import (
    create_access_token, create_refresh_token, decode_token, hash_password,
    verify_password,
)
from app.db.session import get_session
from app.models import Person
from app.schemas.auth import ChangePasswordIn, LoginIn, RefreshIn, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_session)) -> TokenOut:
    person = (await db.execute(select(Person).where(Person.username == body.username))).scalar_one_or_none()
    if not person or not person.password_hash or not verify_password(body.password, person.password_hash):
        raise AppError("invalid_credentials", "账号或密码错误", 401)
    if person.status.value != "active":
        raise AppError("account_disabled", "账号已停用", 403)
    return TokenOut(
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
    )


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_session)) -> TokenOut:
    try:
        payload = decode_token(body.refresh_token)
    except Exception:
        raise AppError("invalid_token", "刷新令牌无效", 401)
    if payload.get("type") != "refresh":
        raise AppError("invalid_token", "刷新令牌无效", 401)
    person = await db.get(Person, int(payload["sub"]))
    if not person or person.status.value != "active":
        raise AppError("account_disabled", "账号不可用", 403)
    return TokenOut(
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
    )
```

- [ ] **Step 4: 注册路由**

`backend/app/api/__init__.py`（空文件）
`backend/app/api/v1/__init__.py`（空文件）

在 `backend/app/main.py` 末尾加入：
```python
from app.api.v1 import auth as auth_router  # noqa: E402

app.include_router(auth_router.router, prefix="/api/v1")
```

- [ ] **Step 5: 写测试**

`backend/tests/test_auth.py`
```python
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
```

- [ ] **Step 6: 跑测试**

Run: `pytest tests/test_auth.py -v`
Expected: `3 passed`。

- [ ] **Step 7: Commit**

```bash
git add backend/app backend/tests/test_auth.py
git commit -m "feat(backend): add jwt auth with password login and refresh"
```

---

## Task 4: 当前用户依赖与角色/机房作用域校验

**Files:**
- Create: `backend/app/core/deps.py`
- Create: `backend/app/core/scope.py`
- Test: `backend/tests/test_deps.py`

- [ ] **Step 1: 写依赖**

`backend/app/core/deps.py`
```python
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_token
from app.db.session import get_session
from app.models import Person
from app.models.enums import Role

bearer = HTTPBearer(auto_error=False)


async def get_current_person(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_session),
) -> Person:
    if cred is None:
        raise AppError("unauthorized", "未登录", 401)
    try:
        payload = decode_token(cred.credentials)
    except Exception:
        raise AppError("unauthorized", "登录已失效", 401)
    if payload.get("type") != "access":
        raise AppError("unauthorized", "登录已失效", 401)
    person = await db.get(Person, int(payload["sub"]))
    if not person or person.status.value != "active":
        raise AppError("unauthorized", "账号不可用", 401)
    return person


def require_roles(*roles: Role):
    async def _dep(person: Person = Depends(get_current_person)) -> Person:
        if person.role not in roles:
            raise AppError("forbidden", "无权访问", 403)
        return person

    return _dep
```

- [ ] **Step 2: 写作用域工具**

`backend/app/core/scope.py`
```python
from app.core.errors import AppError
from app.models import Person
from app.models.enums import Role


def ensure_room_access(actor: Person, room_id: int) -> None:
    """非 admin 只能访问本人机房。"""
    if actor.role == Role.admin:
        return
    if actor.room_id != room_id:
        raise AppError("forbidden", "无权访问其他机房数据", 403)


def resolve_room(actor: Person, room_id: int | None) -> int | None:
    """admin 可指定/为空；其他角色强制为本人机房。"""
    if actor.role == Role.admin:
        return room_id
    if actor.room_id is None:
        raise AppError("forbidden", "当前账号无机房归属", 403)
    if room_id is not None and room_id != actor.room_id:
        raise AppError("forbidden", "无权访问其他机房数据", 403)
    return actor.room_id
```

- [ ] **Step 3: 写测试**

`backend/tests/test_deps.py`
```python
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
```

- [ ] **Step 4: 跑测试**

Run: `pytest tests/test_deps.py -v`
Expected: `4 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend/app/core backend/tests/test_deps.py
git commit -m "feat(backend): add current-user dependency and room scope guards"
```

---

## Task 5: 台站与机房管理（admin）

**Files:**
- Create: `backend/app/schemas/org.py`
- Create: `backend/app/api/v1/org.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_org.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/org.py`
```python
from pydantic import BaseModel, Field


class StationIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class StationOut(BaseModel):
    id: int
    name: str
    status: str

    model_config = {"from_attributes": True}


class RoomIn(BaseModel):
    station_id: int
    name: str = Field(min_length=1, max_length=100)


class RoomOut(BaseModel):
    id: int
    station_id: int
    name: str
    status: str

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 写路由**

`backend/app/api/v1/org.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import not_found
from app.db.session import get_session
from app.models import Person, Room, Station
from app.models.enums import Role
from app.schemas.org import RoomIn, RoomOut, StationIn, StationOut

router = APIRouter(tags=["org"])
admin_only = require_roles(Role.admin)


@router.get("/stations", response_model=list[StationOut])
async def list_stations(db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    rows = (await db.execute(select(Station).order_by(Station.id))).scalars().all()
    return rows


@router.post("/stations", response_model=StationOut, status_code=201)
async def create_station(body: StationIn, db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    st = Station(name=body.name)
    db.add(st)
    await db.commit()
    await db.refresh(st)
    return st


@router.get("/rooms", response_model=list[RoomOut])
async def list_rooms(db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    rows = (await db.execute(select(Room).order_by(Room.id))).scalars().all()
    return rows


@router.post("/rooms", response_model=RoomOut, status_code=201)
async def create_room(body: RoomIn, db: AsyncSession = Depends(get_session), _: Person = Depends(admin_only)):
    if await db.get(Station, body.station_id) is None:
        raise not_found("台站不存在")
    room = Room(station_id=body.station_id, name=body.name)
    db.add(room)
    await db.commit()
    await db.refresh(room)
    return room
```

- [ ] **Step 3: 注册路由并测试**

在 `backend/app/main.py` 加入：
```python
from app.api.v1 import org as org_router  # noqa: E402
app.include_router(org_router.router, prefix="/api/v1")
```

`backend/tests/test_org.py`
```python
from app.core.security import create_access_token
from app.models import Person
from app.models.enums import Role


def _auth(role: Role, room_id=None, pid=99) -> dict:
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_admin_creates_station_and_room(client, session):
    admin = Person(id=99, name="admin", role=Role.admin)
    session.add(admin)
    await session.commit()
    r = await client.post("/api/v1/stations", json={"name": "重庆广播发射台"}, headers=_auth(Role.admin))
    assert r.status_code == 201
    sid = r.json()["id"]
    r2 = await client.post("/api/v1/rooms", json={"station_id": sid, "name": "中波机房"}, headers=_auth(Role.admin))
    assert r2.status_code == 201
    assert r2.json()["station_id"] == sid


async def test_director_cannot_create_station(client, session):
    d = Person(id=98, name="dir", role=Role.director, room_id=1)
    session.add(d)
    await session.commit()
    r = await client.post("/api/v1/stations", json={"name": "X"}, headers=_auth(Role.director, 1, 98))
    assert r.status_code == 403
```

Run: `pytest tests/test_org.py -v` → Expected: `2 passed`。

- [ ] **Step 4: Commit**

```bash
git add backend && git commit -m "feat(backend): add station and room management for admin"
```

---

## Task 6: 人员管理（主任本机房 / admin 全站）

**Files:**
- Create: `backend/app/schemas/person.py`
- Create: `backend/app/api/v1/persons.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_persons.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/person.py`
```python
from pydantic import BaseModel, Field

from app.models.enums import Role


class PersonCreateIn(BaseModel):
    room_id: int | None = None
    name: str = Field(min_length=1, max_length=50)
    employee_no: str | None = None
    role: Role = Role.operator
    phone: str | None = None
    username: str
    password: str = Field(min_length=6)


class PersonUpdateIn(BaseModel):
    name: str | None = None
    role: Role | None = None
    phone: str | None = None
    password: str | None = Field(default=None, min_length=6)


class PersonOut(BaseModel):
    id: int
    room_id: int | None
    name: str
    employee_no: str | None
    role: Role
    phone: str | None
    status: str
    username: str | None

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 写路由（含越权与自我保护）**

`backend/app/api/v1/persons.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, forbidden, not_found
from app.core.security import hash_password
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import Person
from app.models.enums import PersonStatus, Role
from app.schemas.person import PersonCreateIn, PersonOut, PersonUpdateIn

router = APIRouter(prefix="/persons", tags=["persons"])
manager = require_roles(Role.director, Role.admin)


@router.get("", response_model=list[PersonOut])
async def list_persons(
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(manager),
):
    rid = resolve_room(actor, room_id)
    stmt = select(Person).order_by(Person.id)
    if rid is not None:
        stmt = stmt.where(Person.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=PersonOut, status_code=201)
async def create_person(body: PersonCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    if actor.role == Role.director:
        body.room_id = actor.room_id
        if body.role == Role.admin:
            raise forbidden("主任不能创建系统管理员")
    if body.room_id is None and body.role != Role.admin:
        raise AppError("room_required", "非管理员必须指定机房", 400)
    if (await db.execute(select(Person).where(Person.username == body.username))).scalar_one_or_none():
        raise AppError("duplicate_username", "登录名已存在", 409)
    p = Person(
        room_id=body.room_id, name=body.name, employee_no=body.employee_no, role=body.role,
        phone=body.phone, username=body.username, password_hash=hash_password(body.password),
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return p


@router.patch("/{person_id}", response_model=PersonOut)
async def update_person(person_id: int, body: PersonUpdateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
        if body.role == Role.admin:
            raise forbidden("主任不能设系统管理员")
    if actor.id == p.id and body.role is not None and body.role != p.role:
        raise forbidden("不能修改自己的角色")
    if body.name is not None:
        p.name = body.name
    if body.phone is not None:
        p.phone = body.phone
    if body.role is not None:
        p.role = body.role
    if body.password:
        p.password_hash = hash_password(body.password)
    await db.commit()
    await db.refresh(p)
    return p


@router.post("/{person_id}/disable", response_model=PersonOut)
async def disable_person(person_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
    if actor.id == p.id:
        raise forbidden("不能停用自己")
    # 未来未开始班次校验在 Task 7/8 完成后补充（见 Task 8 Step 6）
    p.status = PersonStatus.disabled
    await db.commit()
    await db.refresh(p)
    return p


@router.post("/{person_id}/enable", response_model=PersonOut)
async def enable_person(person_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(manager)):
    p = await db.get(Person, person_id)
    if not p:
        raise not_found("人员不存在")
    if actor.role == Role.director:
        ensure_room_access(actor, p.room_id)
    p.status = PersonStatus.active
    await db.commit()
    await db.refresh(p)
    return p
```

- [ ] **Step 3: 注册路由并写测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import persons as persons_router  # noqa: E402
app.include_router(persons_router.router, prefix="/api/v1")
```

`backend/tests/test_persons.py`
```python
from app.core.security import create_access_token
from app.models import Person, Room, Station
from app.models.enums import Role


def _auth(pid, role, room_id=None):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _room(session, name="中波机房"):
    st = Station(name=f"台{name}")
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
```

Run: `pytest tests/test_persons.py -v` → Expected: `3 passed`。

- [ ] **Step 4: Commit**

```bash
git add backend && git commit -m "feat(backend): person management with room scope and self-protection"
```

---

## Task 7: 班次定义（主任本机房）

**Files:**
- Create: `backend/app/schemas/shift.py`
- Create: `backend/app/api/v1/shifts.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_shifts.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/shift.py`
```python
from datetime import time

from pydantic import BaseModel, Field


class ShiftIn(BaseModel):
    room_id: int | None = None
    name: str = Field(min_length=1, max_length=50)
    start_time: time
    end_time: time
    required_count: int = Field(ge=1)
    color: str = "#409eff"


class ShiftOut(BaseModel):
    id: int
    room_id: int
    name: str
    start_time: time
    end_time: time
    required_count: int
    color: str
    status: str

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 写路由**

`backend/app/api/v1/shifts.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import Person, ShiftDefinition
from app.models.enums import Role, ShiftDefStatus
from app.schemas.shift import ShiftIn, ShiftOut

router = APIRouter(prefix="/shifts", tags=["shifts"])
director = require_roles(Role.director)


@router.get("", response_model=list[ShiftOut])
async def list_shifts(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(ShiftDefinition).order_by(ShiftDefinition.start_time)
    if rid is not None:
        stmt = stmt.where(ShiftDefinition.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=ShiftOut, status_code=201)
async def create_shift(body: ShiftIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, body.room_id)
    sh = ShiftDefinition(
        room_id=rid, name=body.name, start_time=body.start_time, end_time=body.end_time,
        required_count=body.required_count, color=body.color,
    )
    db.add(sh)
    await db.commit()
    await db.refresh(sh)
    return sh


@router.patch("/{shift_id}", response_model=ShiftOut)
async def update_shift(shift_id: int, body: ShiftIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    sh.name, sh.start_time, sh.end_time = body.name, body.start_time, body.end_time
    sh.required_count, sh.color = body.required_count, body.color
    await db.commit()
    await db.refresh(sh)
    return sh


@router.post("/{shift_id}/disable", response_model=ShiftOut)
async def disable_shift(shift_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sh = await db.get(ShiftDefinition, shift_id)
    if not sh:
        raise not_found("班次不存在")
    ensure_room_access(actor, sh.room_id)
    sh.status = ShiftDefStatus.disabled
    await db.commit()
    await db.refresh(sh)
    return sh
```

- [ ] **Step 3: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import shifts as shifts_router  # noqa: E402
app.include_router(shifts_router.router, prefix="/api/v1")
```

`backend/tests/test_shifts.py`
```python
from app.core.security import create_access_token
from app.models import Person, Room, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_director_creates_shift_in_own_room(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.commit()
    resp = await client.post("/api/v1/shifts", json={
        "name": "早班", "start_time": "00:00:00", "end_time": "08:00:00", "required_count": 2,
    }, headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 201
    assert resp.json()["room_id"] == r.id
```

Run: `pytest tests/test_shifts.py -v` → Expected: `1 passed`。

- [ ] **Step 4: Commit**

```bash
git add backend && git commit -m "feat(backend): shift definition management"
```

---

## Task 8: 循环模板（版本化 + 格子校验）

**Files:**
- Create: `backend/app/schemas/template.py`
- Create: `backend/app/services/templates.py`
- Create: `backend/app/api/v1/templates.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_templates.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/template.py`
```python
from datetime import date

from pydantic import BaseModel, Field


class SlotIn(BaseModel):
    day_index: int = Field(ge=1)
    shift_def_id: int
    person_id: int
    slot_index: int = Field(ge=0)


class TemplateIn(BaseModel):
    room_id: int | None = None
    cycle_days: int = Field(ge=1, le=60)
    effective_from: date
    slots: list[SlotIn]


class SlotOut(BaseModel):
    day_index: int
    shift_def_id: int
    person_id: int
    slot_index: int


class TemplateOut(BaseModel):
    id: int
    room_id: int
    version: int
    cycle_days: int
    effective_from: date
    status: str
    slots: list[SlotOut]
```

- [ ] **Step 2: 写模板服务（校验 + 版本递增）**

`backend/app/services/templates.py`
```python
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import CycleTemplate, CycleTemplateSlot, Person, ShiftDefinition
from app.schemas.template import SlotIn


async def validate_slots(db: AsyncSession, room_id: int, slots: list[SlotIn]) -> None:
    shift_ids = {s.shift_def_id for s in slots}
    shifts = {
        s.id: s for s in (await db.execute(
            select(ShiftDefinition).where(ShiftDefinition.id.in_(shift_ids))
        )).scalars().all()
    }
    if len(shifts) != len(shift_ids):
        raise AppError("invalid_shift", "存在无效班次", 400)
    for s in shifts.values():
        if s.room_id != room_id:
            raise AppError("cross_room", "班次不属于本机房", 400)
    person_ids = {s.person_id for s in slots}
    persons = {
        p.id: p for p in (await db.execute(select(Person).where(Person.id.in_(person_ids)))).scalars().all()
    }
    for pid in person_ids:
        p = persons.get(pid)
        if p is None or p.room_id != room_id:
            raise AppError("invalid_person", "存在无效人员", 400)
    # 每个 (day_index, shift_def) 的人数必须等于 required_count
    from collections import defaultdict
    counts: dict[tuple[int, int], int] = defaultdict(int)
    for s in slots:
        counts[(s.day_index, s.shift_def_id)] += 1
    for s in shifts.values():
        for day in range(1, 61):
            need = s.required_count
            got = counts.get((day, s.id), 0)
            if got and got != need:
                raise AppError("count_mismatch", f"班次 {s.name} 第{day}天人数应为{need}", 400)


async def create_template(db: AsyncSession, room_id: int, cycle_days: int, effective_from, slots: list[SlotIn], created_by: int) -> CycleTemplate:
    await validate_slots(db, room_id, slots)
    # 不归档旧版本：按 effective_from 选取"生效日<=目标日"的最新版本，历史与未来并存
    max_ver = (await db.execute(
        select(func.coalesce(func.max(CycleTemplate.version), 0)).where(CycleTemplate.room_id == room_id)
    )).scalar_one()
    tpl = CycleTemplate(
        room_id=room_id, version=max_ver + 1, cycle_days=cycle_days,
        effective_from=effective_from, created_by=created_by,
    )
    db.add(tpl)
    await db.flush()
    for s in slots:
        db.add(CycleTemplateSlot(template_id=tpl.id, day_index=s.day_index, shift_def_id=s.shift_def_id,
                                 person_id=s.person_id, slot_index=s.slot_index))
    await db.flush()
    return tpl
```

- [ ] **Step 3: 写路由**

`backend/app/api/v1/templates.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.core.errors import not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import CycleTemplate, CycleTemplateSlot, Person
from app.models.enums import Role
from app.schemas.template import SlotOut, TemplateIn, TemplateOut
from app.services.templates import create_template

router = APIRouter(prefix="/templates", tags=["templates"])
director = require_roles(Role.director)


async def _to_out(db: AsyncSession, t: CycleTemplate) -> TemplateOut:
    slots = (await db.execute(
        select(CycleTemplateSlot).where(CycleTemplateSlot.template_id == t.id)
    )).scalars().all()
    return TemplateOut(
        id=t.id, room_id=t.room_id, version=t.version, cycle_days=t.cycle_days,
        effective_from=t.effective_from, status=t.status.value,
        slots=[SlotOut(day_index=s.day_index, shift_def_id=s.shift_def_id, person_id=s.person_id,
                       slot_index=s.slot_index) for s in slots],
    )


@router.get("", response_model=list[TemplateOut])
async def list_templates(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, room_id)
    stmt = select(CycleTemplate).order_by(CycleTemplate.version.desc())
    if rid is not None:
        stmt = stmt.where(CycleTemplate.room_id == rid)
    temps = (await db.execute(stmt)).scalars().all()
    return [await _to_out(db, t) for t in temps]


@router.get("/{template_id}", response_model=TemplateOut)
async def get_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    return await _to_out(db, t)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_tpl(body: TemplateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    rid = resolve_room(actor, body.room_id)
    t = await create_template(db, rid, body.cycle_days, body.effective_from, body.slots, actor.id)
    await db.commit()
    await db.refresh(t)
    return await _to_out(db, t)
```

- [ ] **Step 4: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import templates as templates_router  # noqa: E402
app.include_router(templates_router.router, prefix="/api/v1")
```

`backend/tests/test_templates.py`
```python
from datetime import time

from app.core.security import create_access_token
from app.models import Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_create_template_and_version_increment(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.commit()
    headers = _auth(d.id, Role.director, r.id)
    body = {"cycle_days": 2, "effective_from": "2026-12-01",
            "slots": [{"day_index": 1, "shift_def_id": sh.id, "person_id": op.id, "slot_index": 0}]}
    r1 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r1.status_code == 201
    assert r1.json()["version"] == 1
    r2 = await client.post("/api/v1/templates", json=body, headers=headers)
    assert r2.json()["version"] == 2
```

Run: `pytest tests/test_templates.py -v` → Expected: `1 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat(backend): versioned cycle templates with slot validation"
```

---

## Task 9: 排班展开服务（dayIndex 公式）

**Files:**
- Create: `backend/app/services/roster.py`
- Test: `backend/tests/test_roster_expand.py`

- [ ] **Step 1: 写展开服务**

`backend/app/services/roster.py`
```python
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, ShiftDefinition
from app.models.enums import TemplateStatus


def compute_day_index(effective_from: date, duty_date: date, cycle_days: int) -> int:
    return (duty_date - effective_from).days % cycle_days + 1


async def active_template_for(db: AsyncSession, room_id: int, duty_date: date) -> CycleTemplate | None:
    stmt = (
        select(CycleTemplate)
        .where(
            CycleTemplate.room_id == room_id,
            CycleTemplate.status == TemplateStatus.active,
            CycleTemplate.effective_from <= duty_date,
        )
        .order_by(CycleTemplate.effective_from.desc(), CycleTemplate.version.desc())
    )
    return (await db.execute(stmt)).scalars().first()


async def expand_roster(db: AsyncSession, room_id: int, start: date, end: date) -> int:
    """展开 [start, end] 排班；已存在自然键跳过，不覆盖已有业务变更。返回新增条数。"""
    created = 0
    d = start
    while d <= end:
        tpl = await active_template_for(db, room_id, d)
        if tpl is None:
            d += timedelta(days=1)
            continue
        day_index = compute_day_index(tpl.effective_from, d, tpl.cycle_days)
        slots = (await db.execute(
            select(CycleTemplateSlot).where(
                CycleTemplateSlot.template_id == tpl.id,
                CycleTemplateSlot.day_index == day_index,
            )
        )).scalars().all()
        for slot in slots:
            exists = (await db.execute(
                select(DutyShift.id).where(
                    DutyShift.room_id == room_id,
                    DutyShift.duty_date == d,
                    DutyShift.shift_def_id == slot.shift_def_id,
                    DutyShift.slot_index == slot.slot_index,
                )
            )).scalar_one_or_none()
            if exists:
                continue
            sh = await db.get(ShiftDefinition, slot.shift_def_id)
            if sh is None:
                continue
            db.add(DutyShift(
                room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=slot.slot_index,
                shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                required_count=sh.required_count, color=sh.color, template_id=tpl.id,
                original_person_id=slot.person_id, actual_person_id=slot.person_id,
            ))
            created += 1
        d += timedelta(days=1)
    await db.flush()
    return created
```

- [ ] **Step 2: 写测试**

`backend/tests/test_roster_expand.py`
```python
from datetime import date, time

from app.models import CycleTemplate, CycleTemplateSlot, Person, Room, ShiftDefinition, Station
from app.services.roster import compute_day_index, expand_roster


def test_day_index_formula():
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 1), 4) == 1
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 4), 4) == 4
    assert compute_day_index(date(2026, 12, 1), date(2026, 12, 5), 4) == 1


async def test_expand_creates_expected_shifts(session):
    st = Station(name="台A"); session.add(st); await session.flush()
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
```

Run: `pytest tests/test_roster_expand.py -v` → Expected: `2 passed`。

- [ ] **Step 3: Commit**

```bash
git add backend && git commit -m "feat(backend): roster expansion with cycle day index"
```

---

## Task 10: 增量重排与冲突检测

**Files:**
- Create: `backend/app/services/resort.py`
- Test: `backend/tests/test_resort.py`

- [ ] **Step 1: 写重排服务**

`backend/app/services/resort.py`
```python
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CycleTemplate, CycleTemplateSlot, DutyLog, DutyShift, ShiftDefinition
from app.models.enums import DutyStatus
from app.services.roster import active_template_for, compute_day_index


async def _has_business_ref(db: AsyncSession, ds: DutyShift) -> bool:
    if ds.status != DutyStatus.scheduled:
        return True
    if any([ds.leave_request_id, ds.coverage_id, ds.swap_request_id, ds.substitute_request_id]):
        return True
    log_id = (await db.execute(select(DutyLog.id).where(DutyLog.duty_shift_id == ds.id))).scalar_one_or_none()
    return log_id is not None


def _snapshot_from(ds: DutyShift, sh: ShiftDefinition) -> None:
    ds.shift_name, ds.start_time, ds.end_time = sh.name, sh.start_time, sh.end_time
    ds.required_count, ds.color = sh.required_count, sh.color


async def resort_roster(db: AsyncSession, room_id: int, start: date, days: int = 90) -> list[DutyShift]:
    """按当前生效模板对 [start, start+days) 增量对账，返回被标记冲突的排班行。"""
    conflicts: list[DutyShift] = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        tpl = await active_template_for(db, room_id, d)
        if tpl is None:
            continue
        day_index = compute_day_index(tpl.effective_from, d, tpl.cycle_days)
        slots = (await db.execute(
            select(CycleTemplateSlot).where(
                CycleTemplateSlot.template_id == tpl.id,
                CycleTemplateSlot.day_index == day_index,
            )
        )).scalars().all()
        desired = {(s.shift_def_id, s.slot_index): s for s in slots}

        existing = (await db.execute(
            select(DutyShift).where(DutyShift.room_id == room_id, DutyShift.duty_date == d)
        )).scalars().all()
        existing_map = {(e.shift_def_id, e.slot_index): e for e in existing}

        for key, slot in desired.items():
            sh = await db.get(ShiftDefinition, slot.shift_def_id)
            ds = existing_map.get(key)
            if ds is None:
                db.add(DutyShift(
                    room_id=room_id, duty_date=d, shift_def_id=sh.id, slot_index=slot.slot_index,
                    shift_name=sh.name, start_time=sh.start_time, end_time=sh.end_time,
                    required_count=sh.required_count, color=sh.color, template_id=tpl.id,
                    original_person_id=slot.person_id, actual_person_id=slot.person_id,
                ))
                continue
            if await _has_business_ref(db, ds):
                ds.status = DutyStatus.conflict
                ds.conflict_reason = "该班次存在业务引用，需人工处理"
                conflicts.append(ds)
            else:
                ds.original_person_id = slot.person_id
                ds.actual_person_id = slot.person_id
                ds.template_id = tpl.id
                _snapshot_from(ds, sh)

        for key, ds in existing_map.items():
            if key in desired:
                continue
            if await _has_business_ref(db, ds):
                ds.status = DutyStatus.conflict
                ds.conflict_reason = "新模板已删除该班次但存在业务引用"
                conflicts.append(ds)
            else:
                await db.delete(ds)
    await db.flush()
    return conflicts
```

- [ ] **Step 2: 写测试**

`backend/tests/test_resort.py`
```python
from datetime import date, time

from app.models import (
    CycleTemplate, CycleTemplateSlot, DutyShift, Person, Room, ShiftDefinition, Station,
)
from app.models.enums import DutyStatus
from app.services.resort import resort_roster


async def _setup(session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p1 = Person(room_id=r.id, name="李强"); p2 = Person(room_id=r.id, name="王芳")
    session.add_all([p1, p2]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, version=1, cycle_days=1, effective_from=date(2026, 12, 1))
    session.add(tpl); await session.flush()
    session.add(CycleTemplateSlot(template_id=tpl.id, day_index=1, shift_def_id=sh.id, person_id=p1.id, slot_index=0))
    await session.flush()
    return r, sh, p1, p2


async def test_resort_updates_person_when_no_refs(session):
    r, sh, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id)
    session.add(ds); await session.flush()
    # 改模板为 p2
    from sqlalchemy import update
    await session.execute(update(CycleTemplateSlot).where(CycleTemplateSlot.shift_def_id == sh.id).values(person_id=p2.id))
    await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    await session.refresh(ds)
    assert conflicts == []
    assert ds.original_person_id == p2.id


async def test_resort_marks_conflict_when_leave_pending(session):
    r, sh, p1, p2 = await _setup(session)
    ds = DutyShift(room_id=r.id, duty_date=date(2026, 12, 1), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=p1.id, actual_person_id=p1.id, status=DutyStatus.leave_pending)
    session.add(ds); await session.flush()
    conflicts = await resort_roster(session, r.id, date(2026, 12, 1), days=1)
    assert len(conflicts) == 1
    assert ds.status == DutyStatus.conflict
```

Run: `pytest tests/test_resort.py -v` → Expected: `2 passed`。

- [ ] **Step 3: Commit**

```bash
git add backend && git commit -m "feat(backend): incremental resort with conflict detection"
```

---

## Task 11: 排班查询、重排触发、冲突处理、停用前置校验

**Files:**
- Create: `backend/app/schemas/roster.py`
- Create: `backend/app/api/v1/roster.py`
- Modify: `backend/app/api/v1/templates.py`（新增 apply）
- Modify: `backend/app/api/v1/persons.py`（停用前置校验）
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_roster_api.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/roster.py`
```python
from datetime import date, time

from pydantic import BaseModel


class RosterItemOut(BaseModel):
    id: int
    duty_date: date
    shift_def_id: int
    slot_index: int
    shift_name: str
    start_time: time
    end_time: time
    required_count: int
    color: str
    original_person_id: int
    actual_person_id: int
    status: str
    mark: str
    leave_request_id: int | None
    coverage_id: int | None
    conflict_reason: str | None

    model_config = {"from_attributes": True}


class ConflictResolveIn(BaseModel):
    action: str  # keep | apply
```

- [ ] **Step 2: 写排班路由**

`backend/app/api/v1/roster.py`
```python
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError, not_found
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import DutyShift, Person
from app.models.enums import DutyStatus, Role
from app.schemas.roster import ConflictResolveIn, RosterItemOut
from app.services.resort import resort_roster
from app.services.roster import expand_roster

router = APIRouter(prefix="/roster", tags=["roster"])


@router.get("", response_model=list[RosterItemOut])
async def get_roster(
    date_from: date = Query(),
    date_to: date = Query(),
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    rid = resolve_room(actor, room_id)
    stmt = select(DutyShift).where(DutyShift.duty_date.between(date_from, date_to))
    if rid is not None:
        stmt = stmt.where(DutyShift.room_id == rid)
    rows = (await db.execute(stmt.order_by(DutyShift.duty_date, DutyShift.shift_def_id, DutyShift.slot_index))).scalars().all()
    return rows


@router.post("/extend")
async def extend(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    rid = resolve_room(actor, room_id)
    if rid is None:
        raise AppError("room_required", "需指定机房", 400)
    today = date.today()
    created = await expand_roster(db, rid, today, today + timedelta(days=90))
    await db.commit()
    return {"created": created}


@router.get("/conflicts", response_model=list[RosterItemOut])
async def list_conflicts(room_id: int | None = None, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    rid = resolve_room(actor, room_id)
    stmt = select(DutyShift).where(DutyShift.status == DutyStatus.conflict)
    if rid is not None:
        stmt = stmt.where(DutyShift.room_id == rid)
    return (await db.execute(stmt)).scalars().all()


@router.post("/conflicts/{duty_shift_id}/resolve", response_model=RosterItemOut)
async def resolve_conflict(duty_shift_id: int, body: ConflictResolveIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    if actor.role != Role.director:
        raise AppError("forbidden", "仅主任可处理冲突", 403)
    ds = await db.get(DutyShift, duty_shift_id)
    if not ds:
        raise not_found("排班不存在")
    if body.action == "keep":
        ds.status = DutyStatus.scheduled
        ds.conflict_reason = None
    elif body.action == "apply":
        ds.status = DutyStatus.scheduled
        ds.conflict_reason = None
        await resort_roster(db, ds.room_id, ds.duty_date, days=1)
    else:
        raise AppError("bad_action", "不支持的操作", 400)
    await db.commit()
    await db.refresh(ds)
    return ds
```

- [ ] **Step 3: 模板 apply 路由**

在 `backend/app/api/v1/templates.py` 末尾追加：
```python
from app.services.resort import resort_roster  # noqa: E402


@router.post("/{template_id}/apply")
async def apply_template(template_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    t = await db.get(CycleTemplate, template_id)
    if not t:
        raise not_found("模板不存在")
    ensure_room_access(actor, t.room_id)
    conflicts = await resort_roster(db, t.room_id, t.effective_from, days=90)
    await db.commit()
    return {"conflict_count": len(conflicts), "conflict_ids": [c.id for c in conflicts]}
```

- [ ] **Step 4: 停用前置校验**

将 `persons.py` 中 `disable_person` 的注释行替换为：
```python
    from datetime import date as _date
    from sqlalchemy import select as _select
    from app.models import DutyShift as _DutyShift

    today = _date.today()
    future = (await db.execute(
        _select(_DutyShift.id).where(
            _DutyShift.original_person_id == p.id,
            _DutyShift.duty_date >= today,
        )
    )).scalars().all()
    if future:
        raise AppError("has_future_shifts", f"存在 {len(future)} 个未来未开始班次，请先重排清理", 409)
```

- [ ] **Step 5: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import roster as roster_router  # noqa: E402
app.include_router(roster_router.router, prefix="/api/v1")
```

`backend/tests/test_roster_api.py`
```python
from datetime import date, timedelta, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_roster_range_query(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    today = date.today()
    session.add(DutyShift(room_id=r.id, duty_date=today, shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=d.id, actual_person_id=d.id))
    await session.commit()
    resp = await client.get("/api/v1/roster", params={"from": str(today), "to": str(today)},
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_disable_blocked_by_future_shift(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    session.add(DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=3), shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=op.id, actual_person_id=op.id))
    await session.commit()
    resp = await client.post(f"/api/v1/persons/{op.id}/disable", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 409
```

Run: `pytest tests/test_roster_api.py -v` → Expected: `2 passed`。

- [ ] **Step 6: Commit**

```bash
git add backend && git commit -m "feat(backend): roster query, resort apply, conflict resolve, disable guard"
```

---

## Task 12: 请假创建（周历 / 日期范围）与基础状态迁移

**Files:**
- Create: `backend/app/schemas/leave.py`
- Create: `backend/app/services/leave.py`
- Create: `backend/app/api/v1/leave.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_leave.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/leave.py`
```python
from datetime import date

from pydantic import BaseModel, Field


class LeaveCreateIn(BaseModel):
    leave_type: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    shift_ids: list[int] | None = None
    date_from: date | None = None
    date_to: date | None = None


class LeaveOptionOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str
    start_time: str
    end_time: str
    reason: str | None = None


class LeaveItemOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str

    model_config = {"from_attributes": False}


class LeaveOut(BaseModel):
    id: int
    person_id: int
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    items: list[LeaveItemOut]
```

- [ ] **Step 2: 写请假服务**

`backend/app/services/leave.py`
```python
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    Coverage, DutyShift, LeaveRequest, LeaveRequestItem, Message, Person,
)
from app.models.enums import CoverageStatus, DutyStatus, LeaveStatus

ACTIVE_LEAVE = (LeaveStatus.pending, LeaveStatus.awaiting_coverage, LeaveStatus.approved)


async def _blocked_shift_ids(db: AsyncSession, person_id: int) -> set[int]:
    stmt = (
        select(LeaveRequestItem.duty_shift_id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(LeaveRequest.person_id == person_id, LeaveRequest.status.in_(ACTIVE_LEAVE))
    )
    return set((await db.execute(stmt)).scalars().all())


def _skip_reason(ds: DutyShift, blocked: set[int]) -> str | None:
    if ds.duty_date < date.today():
        return "已开始或已结束"
    if ds.status != DutyStatus.scheduled:
        return "已有生效中变更或请假"
    if ds.leave_request_id or ds.id in blocked:
        return "已存在请假"
    if ds.swap_request_id or ds.substitute_request_id:
        return "已有生效中变更"
    return None


async def leave_options(db: AsyncSession, person: Person, date_from: date, date_to: date):
    blocked = await _blocked_shift_ids(db, person.id)
    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.original_person_id == person.id,
            DutyShift.duty_date.between(date_from, date_to),
        ).order_by(DutyShift.duty_date, DutyShift.start_time)
    )).scalars().all()
    available, skipped = [], []
    for ds in rows:
        reason = _skip_reason(ds, blocked)
        item = {"duty_shift_id": ds.id, "duty_date": ds.duty_date, "shift_name": ds.shift_name,
                "start_time": ds.start_time.strftime("%H:%M"), "end_time": ds.end_time.strftime("%H:%M")}
        if reason:
            skipped.append({**item, "reason": reason})
        else:
            available.append({**item, "reason": None})
    return available, skipped


async def create_leave(db: AsyncSession, person: Person, leave_type: str, reason: str,
                       shift_ids: list[int] | None, date_from: date | None, date_to: date | None) -> LeaveRequest:
    blocked = await _blocked_shift_ids(db, person.id)

    if shift_ids is None:
        if date_from is None or date_to is None:
            raise AppError("range_required", "请提供班次或日期范围", 400)
        if date_to < date_from:
            raise AppError("bad_range", "结束日期不能早于开始日期", 400)
        if (date_to - date_from).days > 30:
            raise AppError("range_too_long", "请假范围不能超过 30 天", 400)
        available, _ = await leave_options(db, person, date_from, date_to)
        shift_ids = [o["duty_shift_id"] for o in available]
        if not shift_ids:
            raise AppError("no_available_shift", "范围内无可用班次", 400)

    if not shift_ids:
        raise AppError("no_shift", "请选择班次", 400)

    shifts = (await db.execute(
        select(DutyShift).where(DutyShift.id.in_(shift_ids))
    )).scalars().all()
    if len(shifts) != len(set(shift_ids)):
        raise AppError("invalid_shift", "存在无效班次", 400)
    for ds in shifts:
        if ds.original_person_id != person.id:
            raise AppError("not_yours", "只能对本人班次请假", 403)
        reason_msg = _skip_reason(ds, blocked)
        if reason_msg:
            raise AppError("shift_unavailable", f"班次不可请假：{reason_msg}", 409)

    dates = [ds.duty_date for ds in shifts]
    leave = LeaveRequest(
        room_id=person.room_id, person_id=person.id, leave_type=leave_type, reason=reason,
        date_from=min(dates), date_to=max(dates), status=LeaveStatus.pending,
    )
    db.add(leave)
    await db.flush()
    for ds in shifts:
        db.add(LeaveRequestItem(leave_request_id=leave.id, duty_shift_id=ds.id))
    await db.flush()
    return leave


async def rollback_unstarted(db: AsyncSession, leave: LeaveRequest) -> None:
    """撤回/作废：仅回退未开始班次——撤销顶班任务、排班行恢复 scheduled。"""
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    for item in items:
        ds = await db.get(DutyShift, item.duty_shift_id)
        if ds is None or ds.duty_date < date.today():
            continue
        coverages = (await db.execute(
            select(Coverage).where(Coverage.duty_shift_id == ds.id)
        )).scalars().all()
        for c in coverages:
            if c.status in (CoverageStatus.pending, CoverageStatus.effective):
                c.status = CoverageStatus.revoked
        ds.actual_person_id = ds.original_person_id
        ds.status = DutyStatus.scheduled
        ds.leave_request_id = None
        ds.coverage_id = None
    await db.flush()


async def notify(db: AsyncSession, person_id: int, type_: str, title: str, content: str,
                 ref_type: str | None = None, ref_id: int | None = None) -> None:
    db.add(Message(person_id=person_id, type=type_, title=title, content=content,
                   ref_type=ref_type, ref_id=ref_id))
```

- [ ] **Step 3: 写路由**

`backend/app/api/v1/leave.py`
```python
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import LeaveRequest, LeaveRequestItem, Person
from app.models.enums import LeaveStatus, Role
from app.schemas.leave import LeaveCreateIn, LeaveItemOut, LeaveOptionOut, LeaveOut
from app.services.leave import create_leave, leave_options, rollback_unstarted

router = APIRouter(prefix="/leaves", tags=["leaves"])
director = require_roles(Role.director)


async def _to_out(db: AsyncSession, lv: LeaveRequest) -> LeaveOut:
    rows = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == lv.id)
    )).scalars().all()
    from app.models import DutyShift
    items = []
    for r in rows:
        ds = await db.get(DutyShift, r.duty_shift_id)
        items.append(LeaveItemOut(duty_shift_id=r.duty_shift_id, duty_date=ds.duty_date, shift_name=ds.shift_name))
    return LeaveOut(id=lv.id, person_id=lv.person_id, leave_type=lv.leave_type, reason=lv.reason,
                    date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value, items=items)


@router.get("/options")
async def options(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
                  db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    available, skipped = await leave_options(db, person, date_from, date_to)
    return {
        "available": [LeaveOptionOut(**a) for a in available],
        "skipped": [LeaveOptionOut(**s) for s in skipped],
    }


@router.post("", response_model=LeaveOut, status_code=201)
async def create(body: LeaveCreateIn, db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    if person.role != Role.operator:
        raise AppError("forbidden", "仅值机员可发起请假", 403)
    lv = await create_leave(db, person, body.leave_type, body.reason, body.shift_ids, body.date_from, body.date_to)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.get("", response_model=list[LeaveOut])
async def list_mine(db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc())
    if person.role != Role.admin:
        stmt = stmt.where(LeaveRequest.room_id == person.room_id)
    if person.role == Role.operator:
        stmt = stmt.where(LeaveRequest.person_id == person.id)
    rows = (await db.execute(stmt)).scalars().all()
    return [await _to_out(db, lv) for lv in rows]


@router.post("/{leave_id}/withdraw", response_model=LeaveOut)
async def withdraw(leave_id: int, db: AsyncSession = Depends(get_session), person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status == LeaveStatus.pending:
        lv.status = LeaveStatus.withdrawn
    elif lv.status in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        from app.services.leave import notify
        from app.models import Person as _P
        directors = (await db.execute(
            select(_P.id).where(_P.room_id == lv.room_id, _P.role == Role.director)
        )).scalars().all()
        for did in directors:
            await notify(db, did, "leave_withdraw_request", "请假撤回申请", f"{person.name} 申请撤回请假单 #{lv.id}", "leave", lv.id)
    else:
        raise AppError("bad_state", "当前状态不可撤回", 409)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.post("/{leave_id}/reject", response_model=LeaveOut)
async def reject(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.pending:
        raise AppError("bad_state", "仅待审批单可驳回", 409)
    lv.status = LeaveStatus.rejected
    lv.approved_by = actor.id
    from app.services.leave import notify
    await notify(db, lv.person_id, "leave_rejected", "请假被驳回", f"你的请假单 #{lv.id} 已被驳回", "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)


@router.post("/{leave_id}/void", response_model=LeaveOut)
async def void(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status not in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        raise AppError("bad_state", "仅顶班待确认/已生效可作废", 409)
    await rollback_unstarted(db, lv)
    lv.status = LeaveStatus.voided
    await db.commit()
    await db.refresh(lv)
    return await _to_out(db, lv)
```

- [ ] **Step 4: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import leave as leave_router  # noqa: E402
app.include_router(leave_router.router, prefix="/api/v1")
```

`backend/tests/test_leave.py`
```python
from datetime import date, timedelta, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed_shift(session, days_ahead=3):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator); session.add(op); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=days_ahead), shift_def_id=sh.id,
                   slot_index=0, shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                   required_count=1, original_person_id=op.id, actual_person_id=op.id)
    session.add(ds); await session.flush()
    return r, op, ds


async def test_operator_creates_leave_by_shift_ids(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "婚假", "reason": "结婚", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending"
    assert len(resp.json()["items"]) == 1


async def test_create_leave_by_date_range(client, session):
    r, op, ds = await _seed_shift(session, days_ahead=3)
    await session.commit()
    d0, d1 = date.today() + timedelta(days=2), date.today() + timedelta(days=5)
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "年假", "reason": "休息", "date_from": str(d0), "date_to": str(d1),
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert len(resp.json()["items"]) == 1


async def test_director_rejects_leave(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    leave_id = created.json()["id"]
    resp = await client.post(f"/api/v1/leaves/{leave_id}/reject", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
```

Run: `pytest tests/test_leave.py -v` → Expected: `3 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat(backend): leave creation (week/range), reject, withdraw, void"
```

---

## Task 13: 顶班（指派 / 批量 / 确认 / 拒绝改派 / 强制 / 撤销 / 逐班次落地）

**Files:**
- Create: `backend/app/schemas/coverage.py`
- Create: `backend/app/services/coverage.py`
- Create: `backend/app/api/v1/coverage.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_coverage.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/coverage.py`
```python
from pydantic import BaseModel


class AssignmentIn(BaseModel):
    duty_shift_id: int
    assignee_id: int | None = None


class BatchAssignIn(BaseModel):
    assignments: list[AssignmentIn]


class ReassignIn(BaseModel):
    assignee_id: int


class CandidateOut(BaseModel):
    person_id: int
    name: str
    coverage_30d: int
    holiday: bool
    conflict: bool


class ShiftCandidatesOut(BaseModel):
    duty_shift_id: int
    duty_date: str
    shift_name: str
    candidates: list[CandidateOut]


class CoverageOut(BaseModel):
    id: int
    duty_shift_id: int
    assignee_id: int
    status: str
    forced: bool

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 写顶班服务**

`backend/app/services/coverage.py`
```python
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    Coverage, DutyShift, Holiday, LeaveRequest, LeaveRequestItem, Person,
)
from app.models.enums import CoverageStatus, DutyMark, DutyStatus, LeaveStatus, PersonStatus, Role
from app.services.leave import notify

_CROSS = ("operator",)


def _interval(ds: DutyShift) -> tuple[datetime, datetime]:
    start = datetime.combine(ds.duty_date, ds.start_time)
    end = datetime.combine(ds.duty_date, ds.end_time)
    if ds.end_time <= ds.start_time:
        end += timedelta(days=1)
    return start, end


def _overlaps(a: DutyShift, b: DutyShift) -> bool:
    a0, a1 = _interval(a)
    b0, b1 = _interval(b)
    return a0 < b1 and b0 < a1


async def has_time_conflict(db: AsyncSession, person_id: int, target: DutyShift) -> bool:
    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.actual_person_id == person_id,
            DutyShift.duty_date.between(target.duty_date - timedelta(days=1), target.duty_date + timedelta(days=1)),
        )
    )).scalars().all()
    return any(r.id != target.id and _overlaps(r, target) for r in rows)


async def shift_candidates(db: AsyncSession, target: DutyShift) -> list[dict]:
    persons = (await db.execute(
        select(Person).where(
            Person.room_id == target.room_id,
            Person.status == PersonStatus.active,
            Person.role != Role.operator,
        )
    )).scalars().all()
    holiday = (await db.execute(select(Holiday).where(Holiday.holiday_date == target.duty_date))).scalar_one_or_none()
    since = datetime.now(timezone.utc) - timedelta(days=30)
    out = []
    for p in persons:
        cnt = (await db.execute(
            select(func.count(Coverage.id)).where(
                Coverage.assignee_id == p.id, Coverage.status == CoverageStatus.effective,
                Coverage.created_at >= since,
            )
        )).scalar_one()
        out.append({
            "person_id": p.id, "name": p.name, "coverage_30d": cnt,
            "holiday": holiday is not None,
            "conflict": await has_time_conflict(db, p.id, target),
        })
    out.sort(key=lambda x: (x["conflict"], x["coverage_30d"]))
    return out


async def _finalize_if_done(db: AsyncSession, leave: LeaveRequest) -> None:
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    all_covered = True
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds.status != DutyStatus.covered:
            all_covered = False
            break
    if all_covered and items:
        leave.status = LeaveStatus.approved


async def assign_one(db: AsyncSession, leave: LeaveRequest, ds: DutyShift, assignee_id: int,
                     actor: Person, forced: bool = False) -> Coverage:
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)
    pending = (await db.execute(
        select(Coverage).where(
            Coverage.duty_shift_id == ds.id,
            Coverage.status.in_((CoverageStatus.pending, CoverageStatus.effective)),
        )
    )).scalar_one_or_none()
    if pending:
        raise AppError("already_assigned", "该班次已有顶班任务", 409)
    cov = Coverage(leave_request_id=leave.id, duty_shift_id=ds.id, assignee_id=assignee_id,
                   assigned_by=actor.id, forced=forced)
    db.add(cov)
    await db.flush()
    ds.status = DutyStatus.leave_pending
    ds.leave_request_id = leave.id
    leave.status = LeaveStatus.awaiting_coverage
    if forced:
        await _land(db, cov, ds, leave)
    else:
        await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                     f"你被指派顶班（班次 #{ds.id}），请确认", "coverage", cov.id)
    await db.flush()
    return cov


async def _land(db: AsyncSession, cov: Coverage, ds: DutyShift, leave: LeaveRequest) -> None:
    cov.status = CoverageStatus.effective
    cov.confirmed_at = datetime.now(timezone.utc)
    ds.actual_person_id = cov.assignee_id
    ds.status = DutyStatus.covered
    ds.mark = DutyMark.cover
    ds.coverage_id = cov.id
    await _finalize_if_done(db, leave)


async def confirm(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可确认", 409)
    if cov.assignee_id != actor.id and not cov.forced:
        raise AppError("forbidden", "仅被指派人可确认", 403)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    await _land(db, cov, ds, leave)
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == ds.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "coverage_confirmed", "顶班已确认", f"班次 #{ds.id} 顶班已生效", "coverage", cov.id)
    await db.flush()


async def reject(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可拒绝", 403)
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可拒绝", 409)
    cov.status = CoverageStatus.rejected
    ds = await db.get(DutyShift, cov.duty_shift_id)
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == ds.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "coverage_rejected", "顶班被拒绝", f"班次 #{ds.id} 顶班被拒绝，请改派", "coverage", cov.id)
    await db.flush()


async def reassign(db: AsyncSession, cov: Coverage, assignee_id: int, actor: Person) -> None:
    if cov.status not in (CoverageStatus.pending, CoverageStatus.rejected):
        raise AppError("bad_state", "当前状态不可改派", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)
    cov.assignee_id = assignee_id
    cov.status = CoverageStatus.pending
    cov.forced = False
    await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                 f"你被指派顶班（班次 #{ds.id}），请确认", "coverage", cov.id)
    await db.flush()


async def force(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "仅待确认任务可强制生效", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if await has_time_conflict(db, cov.assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段冲突，不可强制", 409)
    cov.forced = True
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    await _land(db, cov, ds, leave)
    await notify(db, cov.assignee_id, "coverage_forced", "顶班已强制生效", f"班次 #{ds.id} 顶班已被主任强制生效", "coverage", cov.id)
    await db.flush()


async def revoke(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.effective:
        raise AppError("bad_state", "仅已生效顶班可撤销", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds.duty_date < date.today():
        raise AppError("started", "班次已开始，不可撤销", 409)
    cov.status = CoverageStatus.revoked
    ds.actual_person_id = ds.original_person_id
    ds.status = DutyStatus.leave_pending
    ds.mark = DutyMark.none
    ds.coverage_id = None
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave and leave.status == LeaveStatus.approved:
        leave.status = LeaveStatus.awaiting_coverage
    await notify(db, cov.assignee_id, "coverage_revoked", "顶班已撤销", f"班次 #{ds.id} 顶班已撤销", "coverage", cov.id)
    await db.flush()
```

- [ ] **Step 3: 写路由**

`backend/app/api/v1/coverage.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import Coverage, DutyShift, LeaveRequest, LeaveRequestItem, Person
from app.models.enums import Role
from app.schemas.coverage import (
    BatchAssignIn, CandidateOut, CoverageOut, ReassignIn, ShiftCandidatesOut,
)
from app.services import coverage as svc

router = APIRouter(tags=["coverage"])
director = require_roles(Role.director)


@router.get("/leaves/{leave_id}/coverage-candidates", response_model=list[ShiftCandidatesOut])
async def candidates(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave_id)
    )).scalars().all()
    out = []
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds.status.value == "covered":
            continue
        cands = await svc.shift_candidates(db, ds)
        out.append(ShiftCandidatesOut(
            duty_shift_id=ds.id, duty_date=str(ds.duty_date), shift_name=ds.shift_name,
            candidates=[CandidateOut(**c) for c in cands],
        ))
    return out


@router.get("/leaves/{leave_id}/coverages", response_model=list[CoverageOut])
async def leave_coverages(leave_id: int, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    rows = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == leave_id).order_by(Coverage.id)
    )).scalars().all()
    return list(rows)


@router.post("/leaves/{leave_id}/coverages/batch-assign")
async def batch_assign(leave_id: int, body: BatchAssignIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    succeeded, failed = [], []
    for a in body.assignments:
        if a.assignee_id is None:
            continue
        ds = await db.get(DutyShift, a.duty_shift_id)
        try:
            cov = await svc.assign_one(db, leave, ds, a.assignee_id, actor)
            succeeded.append(cov.id)
        except AppError as e:
            failed.append({"duty_shift_id": a.duty_shift_id, "reason": e.detail.get("message")})
    await db.commit()
    return {"succeeded": succeeded, "failed": failed}


@router.patch("/coverages/{coverage_id}/reassign", response_model=CoverageOut)
async def reassign(coverage_id: int, body: ReassignIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.reassign(db, cov, body.assignee_id, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/confirm", response_model=CoverageOut)
async def confirm(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.confirm(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/reject", response_model=CoverageOut)
async def reject(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.reject(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/force", response_model=CoverageOut)
async def force(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.force(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/revoke", response_model=CoverageOut)
async def revoke(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.revoke(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.get("/coverages/mine", response_model=list[CoverageOut])
async def my_coverages(db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)):
    rows = (await db.execute(
        select(Coverage).where(Coverage.assignee_id == actor.id).order_by(Coverage.id.desc())
    )).scalars().all()
    return list(rows)
```

- [ ] **Step 4: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import coverage as coverage_router  # noqa: E402
app.include_router(coverage_router.router, prefix="/api/v1")
```

`backend/tests/test_coverage.py`
```python
from datetime import date, timedelta, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    op = Person(room_id=r.id, name="李强", role=Role.operator)
    d = Person(room_id=r.id, name="张伟", role=Role.director)
    mt = Person(room_id=r.id, name="陈磊", role=Role.maintenance)
    session.add_all([op, d, mt]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=3), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=op.id, actual_person_id=op.id)
    session.add(ds); await session.flush()
    return r, op, d, mt, ds


async def _make_leave(client, r, op, ds):
    return await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))


async def test_full_coverage_flow(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.status_code == 200
    assert len(assign.json()["succeeded"]) == 1
    cov_id = assign.json()["succeeded"][0]
    conf = await client.post(f"/api/v1/coverages/{cov_id}/confirm", headers=_auth(mt.id, Role.maintenance, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"

    mine = await client.get("/api/v1/coverages/mine", headers=_auth(mt.id, Role.maintenance, r.id))
    assert mine.status_code == 200
    assert mine.json()[0]["id"] == cov_id

    covs = await client.get(f"/api/v1/leaves/{lid}/coverages", headers=_auth(d.id, Role.director, r.id))
    assert covs.status_code == 200
    assert covs.json()[0]["status"] == "effective"

    leaves = await client.get("/api/v1/leaves", headers=_auth(d.id, Role.director, r.id))
    target = next(x for x in leaves.json() if x["id"] == lid)
    assert target["status"] == "approved"
```

Run: `pytest tests/test_coverage.py -v` → Expected: `1 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat(backend): coverage assignment, confirm, reject, force, revoke with per-shift landing"
```

---

## Task 14: 换班

**Files:**
- Create: `backend/app/schemas/swap.py`
- Create: `backend/app/services/swap.py`
- Create: `backend/app/api/v1/swap.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_swap.py`

- [ ] **Step 1: 服务与出参**

`backend/app/schemas/swap.py`
```python
from pydantic import BaseModel


class SwapPairIn(BaseModel):
    initiator_shift_id: int
    target_shift_id: int


class SwapCreateIn(BaseModel):
    target_id: int
    pairs: list[SwapPairIn]


class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str

    model_config = {"from_attributes": True}
```

`backend/app/services/swap.py`
```python
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import DutyShift, Person, SwapItem, SwapRequest
from app.models.enums import DutyMark, DutyStatus, Role, SwapStatus
from app.services.leave import notify


async def _valid_shift(db: AsyncSession, shift_id: int, owner_id: int) -> DutyShift:
    ds = await db.get(DutyShift, shift_id)
    if not ds:
        raise AppError("invalid_shift", "班次不存在", 400)
    if ds.original_person_id != owner_id:
        raise AppError("not_yours", "班次不属于该人员", 403)
    if ds.duty_date < date.today() or ds.status != DutyStatus.scheduled or ds.leave_request_id \
            or ds.swap_request_id or ds.substitute_request_id:
        raise AppError("shift_unavailable", "班次不可换班", 409)
    return ds


async def create_swap(db: AsyncSession, initiator: Person, target_id: int, pairs) -> SwapRequest:
    if not pairs or len({p.initiator_shift_id for p in pairs}) != len(pairs):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    initiator_ids = {p.initiator_shift_id for p in pairs}
    target_ids = {p.target_shift_id for p in pairs}
    if initiator_ids & target_ids:
        raise AppError("overlap", "双方班次不得重叠", 400)
    for p in pairs:
        await _valid_shift(db, p.initiator_shift_id, initiator.id)
        await _valid_shift(db, p.target_shift_id, target_id)
    sw = SwapRequest(room_id=initiator.room_id, initiator_id=initiator.id, target_id=target_id)
    db.add(sw)
    await db.flush()
    for p in pairs:
        db.add(SwapItem(swap_request_id=sw.id, initiator_shift_id=p.initiator_shift_id,
                        target_shift_id=p.target_shift_id))
    await notify(db, target_id, "swap_pending", "换班待确认", f"{initiator.name} 向你发起换班", "swap", sw.id)
    await db.flush()
    return sw


async def confirm(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id != sw.target_id:
        raise AppError("forbidden", "仅对方可确认", 403)
    if sw.status != SwapStatus.pending:
        raise AppError("bad_state", "该换班不可确认", 409)
    items = (await db.execute(select(SwapItem).where(SwapItem.swap_request_id == sw.id))).scalars().all()
    for it in items:
        a = await db.get(DutyShift, it.initiator_shift_id)
        b = await db.get(DutyShift, it.target_shift_id)
        a.actual_person_id, b.actual_person_id = sw.target_id, sw.initiator_id
        a.mark = b.mark = DutyMark.swap
        a.swap_request_id = b.swap_request_id = sw.id
        a.status = b.status = DutyStatus.scheduled
    sw.status = SwapStatus.effective
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == sw.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "swap_effective", "换班已生效", f"换班 #{sw.id} 已生效", "swap", sw.id)
    await db.flush()


async def _revert(db: AsyncSession, sw: SwapRequest) -> None:
    items = (await db.execute(select(SwapItem).where(SwapItem.swap_request_id == sw.id))).scalars().all()
    for it in items:
        a = await db.get(DutyShift, it.initiator_shift_id)
        b = await db.get(DutyShift, it.target_shift_id)
        a.actual_person_id, b.actual_person_id = sw.initiator_id, sw.target_id
        a.mark = b.mark = DutyMark.none
        a.swap_request_id = b.swap_request_id = None
    await db.flush()


async def reject(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id != sw.target_id or sw.status != SwapStatus.pending:
        raise AppError("bad_state", "不可拒绝", 409)
    sw.status = SwapStatus.rejected
    await notify(db, sw.initiator_id, "swap_rejected", "换班被拒绝", f"换班 #{sw.id} 被拒绝", "swap", sw.id)
    await db.flush()


async def director_reject(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.room_id != sw.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if sw.status == SwapStatus.effective:
        await _revert(db, sw)
    elif sw.status != SwapStatus.pending:
        raise AppError("bad_state", "当前状态不可驳回", 409)
    sw.status = SwapStatus.director_rejected
    for pid in (sw.initiator_id, sw.target_id):
        await notify(db, pid, "swap_director_rejected", "换班被主任驳回", f"换班 #{sw.id} 已被驳回", "swap", sw.id)
    await db.flush()


async def cancel(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id not in (sw.initiator_id, sw.target_id) and actor.role != Role.director:
        raise AppError("forbidden", "无权取消", 403)
    if sw.status == SwapStatus.effective:
        await _revert(db, sw)
    elif sw.status != SwapStatus.pending:
        raise AppError("bad_state", "当前状态不可取消", 409)
    sw.status = SwapStatus.cancelled
    await db.flush()
```

- [ ] **Step 2: 路由**

`backend/app/api/v1/swap.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import Person, SwapRequest
from app.models.enums import Role
from app.schemas.swap import SwapCreateIn, SwapOut
from app.services import swap as svc

router = APIRouter(prefix="/swaps", tags=["swaps"])
director = require_roles(Role.director)


@router.post("", response_model=SwapOut, status_code=201)
async def create(body: SwapCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await svc.create_swap(db, actor, body.target_id, body.pairs)
    await db.commit()
    await db.refresh(sw)
    return sw


@router.get("", response_model=list[SwapOut])
async def list_swaps(db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    stmt = select(SwapRequest).order_by(SwapRequest.id.desc())
    if actor.role != Role.admin:
        stmt = stmt.where(SwapRequest.room_id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()


async def _get(db, sid):
    sw = await db.get(SwapRequest, sid)
    if not sw:
        raise not_found("换班单不存在")
    return sw


@router.post("/{sid}/confirm", response_model=SwapOut)
async def confirm(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.confirm(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/reject", response_model=SwapOut)
async def reject(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.reject(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/director-reject", response_model=SwapOut)
async def director_reject(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    sw = await _get(db, sid)
    await svc.director_reject(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw


@router.post("/{sid}/cancel", response_model=SwapOut)
async def cancel(sid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    sw = await _get(db, sid)
    await svc.cancel(db, sw, actor)
    await db.commit(); await db.refresh(sw)
    return sw
```

- [ ] **Step 3: 注册路由并测试**

`backend/app/main.py` 加入：
```python
from app.api.v1 import swap as swap_router  # noqa: E402
app.include_router(swap_router.router, prefix="/api/v1")
```

`backend/tests/test_swap.py`
```python
from datetime import date, timedelta, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name="台A"); session.add(st); await session.flush()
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
```

Run: `pytest tests/test_swap.py -v` → Expected: `1 passed`。

- [ ] **Step 4: Commit**

```bash
git add backend && git commit -m "feat(backend): swap requests with confirm, reject, director reject, cancel"
```

---

## Task 15: 代班

**Files:**
- Create: `backend/app/schemas/substitute.py`
- Create: `backend/app/services/substitute.py`
- Create: `backend/app/api/v1/substitute.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_substitute.py`

- [ ] **Step 1: 服务与出参**

`backend/app/schemas/substitute.py`
```python
from pydantic import BaseModel


class SubstituteCreateIn(BaseModel):
    substitute_id: int
    duty_shift_id: int


class SubstituteOut(BaseModel):
    id: int
    requester_id: int
    substitute_id: int
    duty_shift_id: int
    status: str

    model_config = {"from_attributes": True}
```

`backend/app/services/substitute.py`
```python
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import DutyShift, Person, SubstituteRequest
from app.models.enums import DutyMark, DutyStatus, Role, SubstituteStatus
from app.services.coverage import has_time_conflict
from app.services.leave import notify


async def create_substitute(db: AsyncSession, requester: Person, substitute_id: int, duty_shift_id: int) -> SubstituteRequest:
    ds = await db.get(DutyShift, duty_shift_id)
    if not ds or ds.original_person_id != requester.id:
        raise AppError("not_yours", "只能对自己的班次发起代班", 403)
    if ds.duty_date < date.today() or ds.status != DutyStatus.scheduled or ds.leave_request_id \
            or ds.swap_request_id or ds.substitute_request_id:
        raise AppError("shift_unavailable", "班次不可代班", 409)
    sub = await db.get(Person, substitute_id)
    if not sub or sub.room_id != requester.room_id or sub.status.value != "active":
        raise AppError("invalid_substitute", "代班人无效", 400)
    if await has_time_conflict(db, substitute_id, ds):
        raise AppError("time_conflict", "代班人该时段已有值班/顶班/请假", 409)
    req = SubstituteRequest(room_id=requester.room_id, requester_id=requester.id,
                            substitute_id=substitute_id, duty_shift_id=duty_shift_id)
    db.add(req)
    await db.flush()
    await notify(db, substitute_id, "substitute_pending", "代班待确认", f"{requester.name} 请你代班", "substitute", req.id)
    await db.flush()
    return req


async def confirm(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id != req.substitute_id:
        raise AppError("forbidden", "仅代班人可确认", 403)
    if req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "该代班不可确认", 409)
    ds = await db.get(DutyShift, req.duty_shift_id)
    ds.actual_person_id = req.substitute_id
    ds.mark = DutyMark.substitute
    ds.substitute_request_id = req.id
    req.status = SubstituteStatus.effective
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == req.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "substitute_effective", "代班知会", f"班次 #{ds.id} 由 {actor.name} 代班", "substitute", req.id)
    await db.flush()


async def reject(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id != req.substitute_id or req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "不可拒绝", 409)
    req.status = SubstituteStatus.rejected
    await notify(db, req.requester_id, "substitute_rejected", "代班被拒绝", f"代班 #{req.id} 被拒绝", "substitute", req.id)
    await db.flush()


async def cancel(db: AsyncSession, req: SubstituteRequest, actor: Person) -> None:
    if actor.id not in (req.requester_id, req.substitute_id) and actor.role != Role.director:
        raise AppError("forbidden", "无权取消", 403)
    if req.status == SubstituteStatus.effective:
        ds = await db.get(DutyShift, req.duty_shift_id)
        ds.actual_person_id = ds.original_person_id
        ds.mark = DutyMark.none
        ds.substitute_request_id = None
    elif req.status != SubstituteStatus.pending:
        raise AppError("bad_state", "当前状态不可取消", 409)
    req.status = SubstituteStatus.cancelled
    await db.flush()
```

- [ ] **Step 2: 路由与测试**

`backend/app/api/v1/substitute.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.db.session import get_session
from app.models import Person, SubstituteRequest
from app.models.enums import Role
from app.schemas.substitute import SubstituteCreateIn, SubstituteOut
from app.services import substitute as svc

router = APIRouter(prefix="/substitutes", tags=["substitutes"])


@router.post("", response_model=SubstituteOut, status_code=201)
async def create(body: SubstituteCreateIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await svc.create_substitute(db, actor, body.substitute_id, body.duty_shift_id)
    await db.commit(); await db.refresh(req)
    return req


@router.get("", response_model=list[SubstituteOut])
async def list_all(db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    stmt = select(SubstituteRequest).order_by(SubstituteRequest.id.desc())
    if actor.role != Role.admin:
        stmt = stmt.where(SubstituteRequest.room_id == actor.room_id)
    return (await db.execute(stmt)).scalars().all()


async def _get(db, rid):
    req = await db.get(SubstituteRequest, rid)
    if not req:
        raise not_found("代班单不存在")
    return req


@router.post("/{rid}/confirm", response_model=SubstituteOut)
async def confirm(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.confirm(db, req, actor)
    await db.commit(); await db.refresh(req); return req


@router.post("/{rid}/reject", response_model=SubstituteOut)
async def reject(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.reject(db, req, actor)
    await db.commit(); await db.refresh(req); return req


@router.post("/{rid}/cancel", response_model=SubstituteOut)
async def cancel(rid: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    req = await _get(db, rid); await svc.cancel(db, req, actor)
    await db.commit(); await db.refresh(req); return req
```

`backend/app/main.py` 加入：
```python
from app.api.v1 import substitute as substitute_router  # noqa: E402
app.include_router(substitute_router.router, prefix="/api/v1")
```

`backend/tests/test_substitute.py`
```python
from datetime import date, timedelta, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_substitute_confirm(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add_all([a, b]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=date.today() + timedelta(days=2), shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    session.add(ds); await session.commit()
    resp = await client.post("/api/v1/substitutes", json={"substitute_id": b.id, "duty_shift_id": ds.id},
                             headers=_auth(a.id, Role.operator, r.id))
    rid = resp.json()["id"]
    conf = await client.post(f"/api/v1/substitutes/{rid}/confirm", headers=_auth(b.id, Role.operator, r.id))
    assert conf.status_code == 200
    assert conf.json()["status"] == "effective"
```

Run: `pytest tests/test_substitute.py -v` → Expected: `1 passed`。

- [ ] **Step 3: Commit**

```bash
git add backend && git commit -m "feat(backend): substitute requests with time-conflict check"
```

## Task 16: 值班日志与平安天数

**Files:**
- Create: `backend/app/schemas/duty_log.py`
- Create: `backend/app/services/duty_log.py`
- Create: `backend/app/api/v1/duty_logs.py`
- Modify: `backend/app/main.py`（注册路由）
- Test: `backend/tests/test_duty_logs.py`

- [ ] **Step 1: 写出入参**

`backend/app/schemas/duty_log.py`
```python
from datetime import date

from pydantic import BaseModel, Field

_CONCLUSION = "^(normal|abnormal)$"


class DutyLogIn(BaseModel):
    duty_shift_id: int
    conclusion: str = Field(pattern=_CONCLUSION)
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool = False


class DutyLogPatchIn(BaseModel):
    conclusion: str | None = Field(default=None, pattern=_CONCLUSION)
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool | None = None


class DutyLogOut(BaseModel):
    id: int
    duty_shift_id: int
    duty_date: date
    shift_name: str
    author_id: int
    author_name: str | None = None
    conclusion: str
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool
    editable: bool
```

- [ ] **Step 2: 写日志服务（含时间窗与平安天数）**

`backend/app/services/duty_log.py`
```python
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import DutyLog, DutyShift, Person
from app.models.enums import Role
from app.schemas.duty_log import DutyLogIn, DutyLogPatchIn

TZ = ZoneInfo("Asia/Shanghai")


def shift_bounds(ds: DutyShift) -> tuple[datetime, datetime]:
    """返回班次的北京时间起止；end<=start 视为跨天。"""
    start = datetime.combine(ds.duty_date, ds.start_time, tzinfo=TZ)
    end = datetime.combine(ds.duty_date, ds.end_time, tzinfo=TZ)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def is_editable(ds: DutyShift, now: datetime | None = None) -> bool:
    now = now or datetime.now(TZ)
    start, end = shift_bounds(ds)
    return start <= now <= end + timedelta(hours=24)


def can_fill(actor: Person, ds: DutyShift) -> bool:
    if actor.role == Role.director and actor.room_id == ds.room_id:
        return True
    return ds.actual_person_id == actor.id


async def upsert_log(db: AsyncSession, actor: Person, payload: DutyLogIn) -> DutyLog:
    ds = await db.get(DutyShift, payload.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if actor.role != Role.admin and ds.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if not can_fill(actor, ds):
        raise AppError("forbidden", "仅当班人或机房主任可填写日志", 403)
    if not is_editable(ds):
        raise AppError("window_closed", "不在可填写时间窗内", 409)

    log = (await db.execute(
        select(DutyLog).where(DutyLog.duty_shift_id == ds.id)
    )).scalar_one_or_none()
    data = payload.model_dump(exclude={"duty_shift_id"})
    if log is None:
        log = DutyLog(duty_shift_id=ds.id, room_id=ds.room_id, author_id=actor.id, **data)
        db.add(log)
    else:
        if log.author_id != actor.id and not (actor.role == Role.director and actor.room_id == ds.room_id):
            raise AppError("forbidden", "仅填写人或主任可修改", 403)
        for key, value in data.items():
            setattr(log, key, value)
    await db.flush()
    return log


async def update_log(db: AsyncSession, actor: Person, log_id: int, patch: DutyLogPatchIn) -> DutyLog:
    log = await db.get(DutyLog, log_id)
    if log is None:
        raise AppError("not_found", "日志不存在", 404)
    if log.author_id != actor.id and not (actor.role == Role.director and actor.room_id == log.room_id):
        raise AppError("forbidden", "仅填写人或主任可修改", 403)
    ds = await db.get(DutyShift, log.duty_shift_id)
    if ds is None or not is_editable(ds):
        raise AppError("window_closed", "日志已超过可修改时限", 409)
    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(log, key, value)
    await db.flush()
    return log


async def safe_days(db: AsyncSession, room_id: int) -> int:
    """自最近一条安播事故日志的次日（或机房首个排班日）起算。"""
    last_incident = (await db.execute(
        select(DutyShift.duty_date)
        .join(DutyLog, DutyLog.duty_shift_id == DutyShift.id)
        .where(DutyShift.room_id == room_id, DutyLog.has_broadcast_incident.is_(True))
        .order_by(DutyShift.duty_date.desc())
        .limit(1)
    )).scalar_one_or_none()
    if last_incident is None:
        last_incident = (await db.execute(
            select(func.min(DutyShift.duty_date)).where(DutyShift.room_id == room_id)
        )).scalar_one_or_none()
    anchor = last_incident or date.today()
    return max((date.today() - anchor).days, 0)
```

- [ ] **Step 3: 写路由**

`backend/app/api/v1/duty_logs.py`
```python
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import DutyLog, DutyShift, Person
from app.schemas.duty_log import DutyLogIn, DutyLogOut, DutyLogPatchIn
from app.services.duty_log import is_editable, safe_days, update_log, upsert_log

router = APIRouter(prefix="/duty-logs", tags=["duty-logs"])


async def _to_out(db: AsyncSession, log: DutyLog) -> DutyLogOut:
    ds = await db.get(DutyShift, log.duty_shift_id)
    author = await db.get(Person, log.author_id)
    return DutyLogOut(
        id=log.id, duty_shift_id=log.duty_shift_id, duty_date=ds.duty_date, shift_name=ds.shift_name,
        author_id=log.author_id, author_name=author.name if author else None,
        conclusion=log.conclusion.value, equipment_status=log.equipment_status,
        issues_handling=log.issues_handling, handover=log.handover, remark=log.remark,
        has_broadcast_incident=log.has_broadcast_incident, editable=is_editable(ds),
    )


@router.get("/safe-days")
async def get_safe_days(room_id: int | None = None, db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> dict:
    rid = resolve_room(actor, room_id)
    if rid is None:
        return {"room_id": None, "safe_days": 0}
    return {"room_id": rid, "safe_days": await safe_days(db, rid)}


@router.get("", response_model=list[DutyLogOut])
async def list_logs(room_id: int | None = None, date_from: date | None = None, date_to: date | None = None,
                    db: AsyncSession = Depends(get_session),
                    actor: Person = Depends(get_current_person)) -> list[DutyLogOut]:
    rid = resolve_room(actor, room_id)
    stmt = select(DutyLog).join(DutyShift, DutyShift.id == DutyLog.duty_shift_id)
    if rid is not None:
        stmt = stmt.where(DutyLog.room_id == rid)
    if date_from is not None:
        stmt = stmt.where(DutyShift.duty_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(DutyShift.duty_date <= date_to)
    rows = (await db.execute(stmt.order_by(DutyShift.duty_date.desc(), DutyShift.start_time))).scalars().all()
    return [await _to_out(db, log) for log in rows]


@router.post("", response_model=DutyLogOut, status_code=201)
async def create_log(body: DutyLogIn, db: AsyncSession = Depends(get_session),
                     actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await upsert_log(db, actor, body)
    await db.commit()
    await db.refresh(log)
    return await _to_out(db, log)


@router.get("/{log_id}", response_model=DutyLogOut)
async def get_log(log_id: int, db: AsyncSession = Depends(get_session),
                  actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await db.get(DutyLog, log_id)
    if log is None:
        raise not_found("日志不存在")
    resolve_room(actor, log.room_id)
    return await _to_out(db, log)


@router.patch("/{log_id}", response_model=DutyLogOut)
async def patch_log(log_id: int, body: DutyLogPatchIn, db: AsyncSession = Depends(get_session),
                    actor: Person = Depends(get_current_person)) -> DutyLogOut:
    log = await update_log(db, actor, log_id, body)
    await db.commit()
    await db.refresh(log)
    return await _to_out(db, log)
```

- [ ] **Step 4: 注册路由并写测试**

`backend/app/main.py` 末尾追加：
```python
from app.api.v1 import duty_logs as duty_logs_router  # noqa: E402

app.include_router(duty_logs_router.router, prefix="/api/v1")
```

`backend/tests/test_duty_logs.py`
```python
from datetime import date, time, timedelta

from app.core.security import create_access_token
from app.models import DutyLog, DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session, duty_date: date):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    session.add(a); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    ds = DutyShift(room_id=r.id, duty_date=duty_date, shift_def_id=sh.id, slot_index=0,
                   shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                   original_person_id=a.id, actual_person_id=a.id)
    session.add(ds); await session.commit()
    return r, a, ds


async def test_fill_log_today(client, session):
    r, a, ds = await _seed(session, date.today())
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal", "equipment_status": "正常",
        "handover": "无异常", "has_broadcast_incident": False,
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 201
    assert resp.json()["conclusion"] == "normal"
    assert resp.json()["editable"] is True


async def test_non_owner_forbidden(client, session):
    r, a, ds = await _seed(session, date.today())
    other = Person(room_id=r.id, name="王芳", role=Role.operator)
    session.add(other); await session.commit()
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal",
    }, headers=_auth(other.id, Role.operator, r.id))
    assert resp.status_code == 403


async def test_historical_shift_window_closed(client, session):
    r, a, ds = await _seed(session, date.today() - timedelta(days=3))
    resp = await client.post("/api/v1/duty-logs", json={
        "duty_shift_id": ds.id, "conclusion": "normal",
    }, headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 409


async def test_safe_days_after_incident(client, session):
    r, a, ds = await _seed(session, date.today() - timedelta(days=10))
    session.add(DutyLog(duty_shift_id=ds.id, room_id=r.id, author_id=a.id,
                        conclusion="abnormal", has_broadcast_incident=True))
    await session.commit()
    resp = await client.get("/api/v1/duty-logs/safe-days", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    assert resp.json()["safe_days"] == 10
```

Run: `pytest tests/test_duty_logs.py -v` → Expected: `4 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat(backend): duty logs with edit window and safe days"
```

---

## Task 17: 月度考勤（实时计算）

**Files:**
- Create: `backend/app/services/attendance.py`
- Create: `backend/app/api/v1/attendance.py`
- Modify: `backend/app/main.py`（注册路由）
- Test: `backend/tests/test_attendance.py`

- [ ] **Step 1: 写考勤服务**

`backend/app/services/attendance.py`
```python
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DutyShift, Person, ShiftDefinition
from app.models.enums import DutyMark, DutyStatus


def month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
    return start, end


def _kind(ds: DutyShift, person_id: int) -> str | None:
    """返回该排班行对某人的考勤归属：duty/cover/substitute/leave，不归属返回 None。"""
    if ds.actual_person_id == person_id:
        if ds.status == DutyStatus.leave_pending:
            return None
        if ds.mark == DutyMark.cover:
            return "cover"
        if ds.mark == DutyMark.substitute:
            return "substitute"
        return "duty"
    if ds.original_person_id == person_id and ds.status == DutyStatus.covered:
        return "leave"
    return None


async def monthly(db: AsyncSession, room_id: int, year: int, month: int) -> dict:
    start, end = month_range(year, month)
    persons = (await db.execute(
        select(Person).where(Person.room_id == room_id).order_by(Person.id)
    )).scalars().all()
    defs = (await db.execute(
        select(ShiftDefinition).where(ShiftDefinition.room_id == room_id)
        .order_by(ShiftDefinition.start_time)
    )).scalars().all()
    shifts = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == room_id,
            DutyShift.duty_date >= start,
            DutyShift.duty_date < end,
        )
    )).scalars().all()

    rows = []
    for p in persons:
        duty: dict[str, int] = defaultdict(int)
        leave = cover = substitute = 0
        for ds in shifts:
            kind = _kind(ds, p.id)
            if kind is None:
                continue
            if kind == "leave":
                leave += 1
            elif kind == "cover":
                cover += 1
                duty[str(ds.shift_def_id)] += 1
            elif kind == "substitute":
                substitute += 1
                duty[str(ds.shift_def_id)] += 1
            else:
                duty[str(ds.shift_def_id)] += 1
        rows.append({
            "person_id": p.id, "name": p.name, "role": p.role.value, "status": p.status.value,
            "duty_counts": dict(duty), "total_duty": sum(duty.values()),
            "leave_count": leave, "cover_count": cover, "substitute_count": substitute,
        })
    columns = [{"id": d.id, "name": d.name, "color": d.color} for d in defs]
    return {"year": year, "month": month, "columns": columns, "rows": rows}


async def person_detail(db: AsyncSession, person: Person, year: int, month: int) -> dict:
    start, end = month_range(year, month)
    shifts = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == person.room_id,
            DutyShift.duty_date >= start,
            DutyShift.duty_date < end,
        ).order_by(DutyShift.duty_date, DutyShift.start_time)
    )).scalars().all()
    items = []
    for ds in shifts:
        kind = _kind(ds, person.id)
        if kind is None:
            continue
        items.append({
            "duty_shift_id": ds.id, "duty_date": ds.duty_date.isoformat(),
            "shift_name": ds.shift_name, "kind": kind, "status": ds.status.value,
        })
    return {"person_id": person.id, "name": person.name, "year": year, "month": month, "items": items}
```

- [ ] **Step 2: 写路由**

`backend/app/api/v1/attendance.py`
```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.core.scope import ensure_room_access, resolve_room
from app.db.session import get_session
from app.models import Person
from app.models.enums import Role
from app.services.attendance import monthly, person_detail

router = APIRouter(prefix="/attendance", tags=["attendance"])


@router.get("/monthly")
async def get_monthly(room_id: int | None = None,
                      year: int = Query(ge=2000, le=2100),
                      month: int = Query(ge=1, le=12),
                      db: AsyncSession = Depends(get_session),
                      actor: Person = Depends(get_current_person)) -> dict:
    rid = resolve_room(actor, room_id)
    if rid is None:
        return {"year": year, "month": month, "columns": [], "rows": []}
    return await monthly(db, rid, year, month)


@router.get("/person/{person_id}")
async def get_person_detail(person_id: int,
                            year: int = Query(ge=2000, le=2100),
                            month: int = Query(ge=1, le=12),
                            db: AsyncSession = Depends(get_session),
                            actor: Person = Depends(get_current_person)) -> dict:
    person = await db.get(Person, person_id)
    if person is None:
        raise not_found("人员不存在")
    if actor.role not in (Role.admin, Role.director) and actor.id != person.id:
        raise not_found("人员不存在")
    if person.room_id is not None:
        ensure_room_access(actor, person.room_id)
    return await person_detail(db, person, year, month)
```

- [ ] **Step 3: 注册路由并写测试**

`backend/app/main.py` 末尾追加：
```python
from app.api.v1 import attendance as attendance_router  # noqa: E402

app.include_router(attendance_router.router, prefix="/api/v1")
```

`backend/tests/test_attendance.py`
```python
from datetime import date, time

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import DutyMark, DutyStatus, Role

YEAR, MONTH = 2026, 12


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    b = Person(room_id=r.id, name="王芳", role=Role.maintenance)
    d = Person(room_id=r.id, name="张主任", role=Role.director)
    session.add_all([a, b, d]); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()

    def mk(day, person, actual=None, status=DutyStatus.scheduled, mark=DutyMark.none):
        return DutyShift(room_id=r.id, duty_date=date(YEAR, MONTH, day), shift_def_id=sh.id, slot_index=0,
                         shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                         original_person_id=person.id, actual_person_id=(actual or person).id,
                         status=status, mark=mark)

    session.add_all([
        mk(1, a),                                             # a 值班 1 次
        mk(2, a, status=DutyStatus.covered, actual=b, mark=DutyMark.cover),  # a 请假 1 次，b 顶班 1 次
        mk(3, a, actual=b, mark=DutyMark.substitute),          # b 代班 1 次
    ])
    await session.commit()
    return r, a, b, d


async def test_monthly_counts(client, session):
    r, a, b, d = await _seed(session)
    resp = await client.get(f"/api/v1/attendance/monthly?year={YEAR}&month={MONTH}",
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    rows = {row["person_id"]: row for row in resp.json()["rows"]}
    assert rows[a.id]["total_duty"] == 1
    assert rows[a.id]["leave_count"] == 1
    assert rows[b.id]["cover_count"] == 1
    assert rows[b.id]["substitute_count"] == 1
    assert rows[b.id]["total_duty"] == 2


async def test_person_detail_scoped(client, session):
    r, a, b, d = await _seed(session)
    resp = await client.get(f"/api/v1/attendance/person/{a.id}?year={YEAR}&month={MONTH}",
                            headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    kinds = [item["kind"] for item in resp.json()["items"]]
    assert kinds.count("duty") == 1 and kinds.count("leave") == 1
```

- [ ] **Step 4: 跑测试**

Run: `pytest tests/test_attendance.py -v`
Expected: `2 passed`。

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat(backend): realtime monthly attendance and person detail"
```

## Task 18: 消息中心与操作日志

**Files:**
- Create: `backend/app/schemas/message.py`
- Create: `backend/app/api/v1/messages.py`
- Create: `backend/app/services/audit.py`
- Create: `backend/app/api/v1/audit.py`
- Modify: `backend/app/api/v1/leave.py`（驳回/作废写审计）
- Modify: `backend/app/main.py`（注册路由）
- Test: `backend/tests/test_messages_audit.py`

- [ ] **Step 1: 写消息出入参与路由**

`backend/app/schemas/message.py`
```python
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    content: str
    ref_type: str | None = None
    ref_id: int | None = None
    is_read: bool
    created_at: datetime
```

`backend/app/api/v1/messages.py`
```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import not_found
from app.db.session import get_session
from app.models import Message, Person
from app.schemas.message import MessageOut

router = APIRouter(prefix="/messages", tags=["messages"])


@router.get("", response_model=list[MessageOut])
async def list_messages(unread_only: bool = False, limit: int = Query(50, ge=1, le=200),
                        db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> list[Message]:
    stmt = select(Message).where(Message.person_id == actor.id)
    if unread_only:
        stmt = stmt.where(Message.is_read.is_(False))
    rows = (await db.execute(stmt.order_by(Message.created_at.desc()).limit(limit))).scalars().all()
    return list(rows)


@router.post("/{message_id}/read", response_model=MessageOut)
async def read_message(message_id: int, db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)) -> Message:
    msg = await db.get(Message, message_id)
    if msg is None or msg.person_id != actor.id:
        raise not_found("消息不存在")
    msg.is_read = True
    await db.commit()
    await db.refresh(msg)
    return msg


@router.post("/read-all")
async def read_all(db: AsyncSession = Depends(get_session),
                   actor: Person = Depends(get_current_person)) -> dict:
    await db.execute(
        update(Message).where(Message.person_id == actor.id, Message.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return {"ok": True}
```

- [ ] **Step 2: 写审计服务与查询路由**

`backend/app/services/audit.py`
```python
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def write_audit(db: AsyncSession, actor_id: int, action: str, room_id: int | None = None,
                target_type: str | None = None, target_id: int | None = None,
                detail: dict | None = None) -> None:
    """在调用方事务内追加审计记录，由调用方统一 commit。"""
    db.add(AuditLog(actor_id=actor_id, action=action, room_id=room_id,
                    target_type=target_type, target_id=target_id, detail=detail))
```

`backend/app/api/v1/audit.py`
```python
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_roles
from app.db.session import get_session
from app.models import AuditLog, Person
from app.models.enums import Role

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
async def list_audit_logs(room_id: int | None = None, action: str | None = None,
                          actor_id: int | None = None,
                          date_from: datetime | None = None, date_to: datetime | None = None,
                          limit: int = Query(200, ge=1, le=1000),
                          db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(require_roles(Role.director, Role.admin))) -> list[dict]:
    stmt = select(AuditLog)
    if actor.role == Role.director:
        stmt = stmt.where(AuditLog.room_id == actor.room_id)
    elif room_id is not None:
        stmt = stmt.where(AuditLog.room_id == room_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    rows = (await db.execute(stmt.order_by(AuditLog.id.desc()).limit(limit))).scalars().all()
    return [
        {"id": r.id, "room_id": r.room_id, "actor_id": r.actor_id, "action": r.action,
         "target_type": r.target_type, "target_id": r.target_id, "detail": r.detail,
         "created_at": r.created_at.isoformat()}
        for r in rows
    ]
```

- [ ] **Step 3: 在请假驳回/作废写入审计**

`backend/app/api/v1/leave.py` 顶部 import 区追加：
```python
from app.services.audit import write_audit
```

在 `reject()` 的 `lv.approved_by = actor.id` 之后插入：
```python
    write_audit(db, actor.id, "leave.reject", lv.room_id, "leave", lv.id)
```

在 `void()` 的 `lv.status = LeaveStatus.voided` 之后插入：
```python
    write_audit(db, actor.id, "leave.void", lv.room_id, "leave", lv.id)
```

- [ ] **Step 4: 注册路由并写测试**

`backend/app/main.py` 末尾追加：
```python
from app.api.v1 import audit as audit_router  # noqa: E402
from app.api.v1 import messages as messages_router  # noqa: E402

app.include_router(messages_router.router, prefix="/api/v1")
app.include_router(audit_router.router, prefix="/api/v1")
```

`backend/tests/test_messages_audit.py`
```python
from datetime import date, timedelta

from app.core.security import create_access_token
from app.models import LeaveRequest, Person, Room, Station
from app.models.enums import LeaveStatus, Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    a = Person(room_id=r.id, name="李强", role=Role.operator)
    d = Person(room_id=r.id, name="张主任", role=Role.director)
    session.add_all([a, d]); await session.flush()
    lv = LeaveRequest(room_id=r.id, person_id=a.id, leave_type="事假", reason="家事",
                      date_from=date.today() + timedelta(days=1),
                      date_to=date.today() + timedelta(days=1), status=LeaveStatus.pending)
    session.add(lv); await session.commit()
    return r, a, d, lv


async def test_reject_creates_message_and_audit(client, session):
    r, a, d, lv = await _seed(session)
    resp = await client.post(f"/api/v1/leaves/{lv.id}/reject", headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200

    msgs = await client.get("/api/v1/messages", headers=_auth(a.id, Role.operator, r.id))
    assert msgs.status_code == 200
    assert any(m["title"] == "请假被驳回" for m in msgs.json())

    logs = await client.get("/api/v1/audit-logs?action=leave.reject",
                            headers=_auth(d.id, Role.director, r.id))
    assert logs.status_code == 200
    assert len(logs.json()) == 1
    assert logs.json()[0]["target_id"] == lv.id


async def test_operator_cannot_read_audit(client, session):
    r, a, d, lv = await _seed(session)
    resp = await client.get("/api/v1/audit-logs", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 403


async def test_read_all_messages(client, session):
    r, a, d, lv = await _seed(session)
    await client.post(f"/api/v1/leaves/{lv.id}/reject", headers=_auth(d.id, Role.director, r.id))
    resp = await client.post("/api/v1/messages/read-all", headers=_auth(a.id, Role.operator, r.id))
    assert resp.status_code == 200
    unread = await client.get("/api/v1/messages?unread_only=true",
                              headers=_auth(a.id, Role.operator, r.id))
    assert unread.json() == []
```

- [ ] **Step 5: 跑测试并提交**

Run: `pytest tests/test_messages_audit.py -v`
Expected: `3 passed`。

```bash
git add backend && git commit -m "feat(backend): in-app messages and audit logs"
```

---

## Task 19: 首页驾驶舱与 APScheduler 续展

**Files:**
- Create: `backend/app/services/dashboard.py`
- Create: `backend/app/api/v1/dashboard.py`
- Create: `backend/app/jobs/__init__.py`
- Create: `backend/app/jobs/scheduler.py`
- Modify: `backend/app/core/config.py`（新增 `scheduler_enabled`）
- Modify: `backend/app/main.py`（lifespan 启动调度器、注册路由）
- Test: `backend/tests/test_dashboard_scheduler.py`

- [ ] **Step 1: 写驾驶舱服务**

`backend/app/services/dashboard.py`
```python
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Coverage, DutyShift, LeaveRequest, Message, Person, SubstituteRequest, SwapRequest
from app.models.enums import CoverageStatus, DutyStatus, LeaveStatus, SubstituteStatus, SwapStatus
from app.services.duty_log import safe_days


async def overview(db: AsyncSession, actor: Person, room_id: int | None) -> dict:
    today = date.today()
    rid = room_id if room_id is not None else actor.room_id

    today_shifts: list[dict] = []
    if rid is not None:
        rows = (await db.execute(
            select(DutyShift).where(DutyShift.room_id == rid, DutyShift.duty_date == today)
            .order_by(DutyShift.start_time, DutyShift.slot_index)
        )).scalars().all()
        person_ids = {r.actual_person_id for r in rows}
        names: dict[int, str] = {}
        if person_ids:
            names = dict((await db.execute(
                select(Person.id, Person.name).where(Person.id.in_(person_ids))
            )).all())
        today_shifts = [
            {"duty_shift_id": r.id, "shift_name": r.shift_name,
             "start_time": r.start_time.strftime("%H:%M"), "end_time": r.end_time.strftime("%H:%M"),
             "person_name": names.get(r.actual_person_id), "status": r.status.value, "mark": r.mark.value}
            for r in rows
        ]

    my_upcoming = [
        {"duty_shift_id": r.id, "duty_date": r.duty_date.isoformat(), "shift_name": r.shift_name,
         "start_time": r.start_time.strftime("%H:%M"), "end_time": r.end_time.strftime("%H:%M")}
        for r in (await db.execute(
            select(DutyShift).where(DutyShift.actual_person_id == actor.id, DutyShift.duty_date >= today)
            .order_by(DutyShift.duty_date, DutyShift.start_time).limit(5)
        )).scalars().all()
    ]

    async def _count(stmt) -> int:
        return (await db.execute(stmt)).scalar_one() or 0

    pending = {
        "coverages": await _count(select(func.count(Coverage.id)).where(
            Coverage.assignee_id == actor.id, Coverage.status == CoverageStatus.pending)),
        "swaps": await _count(select(func.count(SwapRequest.id)).where(
            SwapRequest.target_id == actor.id, SwapRequest.status == SwapStatus.pending)),
        "substitutes": await _count(select(func.count(SubstituteRequest.id)).where(
            SubstituteRequest.substitute_id == actor.id, SubstituteRequest.status == SubstituteStatus.pending)),
    }
    if rid is not None:
        pending["leaves"] = await _count(select(func.count(LeaveRequest.id)).where(
            LeaveRequest.room_id == rid, LeaveRequest.status == LeaveStatus.pending))
        pending["conflicts"] = await _count(select(func.count(DutyShift.id)).where(
            DutyShift.room_id == rid, DutyShift.status == DutyStatus.conflict))
        pending["leave_pending"] = await _count(select(func.count(DutyShift.id)).where(
            DutyShift.room_id == rid, DutyShift.status == DutyStatus.leave_pending))

    unread = await _count(select(func.count(Message.id)).where(
        Message.person_id == actor.id, Message.is_read.is_(False)))

    return {
        "room_id": rid, "today": today.isoformat(), "today_shifts": today_shifts,
        "my_upcoming": my_upcoming, "pending": pending,
        "safe_days": await safe_days(db, rid) if rid is not None else None,
        "unread_messages": unread,
    }
```

- [ ] **Step 2: 写驾驶舱路由**

`backend/app/api/v1/dashboard.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.scope import resolve_room
from app.db.session import get_session
from app.models import Person
from app.services.dashboard import overview

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def get_dashboard(room_id: int | None = None, db: AsyncSession = Depends(get_session),
                        actor: Person = Depends(get_current_person)) -> dict:
    return await overview(db, actor, resolve_room(actor, room_id))
```

- [ ] **Step 3: 写调度任务**

`backend/app/jobs/__init__.py`（空文件）

`backend/app/jobs/scheduler.py`
```python
from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.models import Room
from app.services.roster import expand_roster

scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


async def extend_all_rooms(db: AsyncSession, start: date, end: date) -> int:
    total = 0
    room_ids = (await db.execute(
        select(Room.id).where(Room.status == "active")
    )).scalars().all()
    for rid in room_ids:
        total += await expand_roster(db, rid, start, end)
    return total


async def daily_extend() -> int:
    async with SessionLocal() as db:
        today = date.today()
        total = await extend_all_rooms(db, today, today + timedelta(days=120))
        await db.commit()
        return total


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(daily_extend, CronTrigger(hour=1, minute=0),
                      id="daily_extend", replace_existing=True)
    scheduler.start()


def shutdown_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
```

- [ ] **Step 4: 接线 main.py 与配置**

`backend/app/core/config.py` 在 `anyservice_service_name` 之后新增一行：
```python
    scheduler_enabled: bool = True
```

`backend/app/main.py` 将 `app = FastAPI(title="值班管理系统 API", version="0.1.0")` 替换为：
```python
from contextlib import asynccontextmanager

from app.core.config import settings
from app.jobs.scheduler import shutdown_scheduler, start_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.scheduler_enabled:
        start_scheduler()
    yield
    if settings.scheduler_enabled:
        shutdown_scheduler()


app = FastAPI(title="值班管理系统 API", version="0.1.0", lifespan=lifespan)
```

并在文件末尾追加：
```python
from app.api.v1 import dashboard as dashboard_router  # noqa: E402

app.include_router(dashboard_router.router, prefix="/api/v1")
```

- [ ] **Step 5: 写测试并跑通**

`backend/tests/test_dashboard_scheduler.py`
```python
from datetime import date, time, timedelta

from app.core.security import create_access_token
from app.jobs.scheduler import extend_all_rooms
from app.models import CycleTemplate, CycleTemplateSlot, DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def test_dashboard_returns_today_and_upcoming(client, session):
    st = Station(name="台A"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="中波"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="李强", role=Role.operator)
    session.add(p); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1)
    session.add(sh); await session.flush()
    session.add(DutyShift(room_id=r.id, duty_date=date.today(), shift_def_id=sh.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0), required_count=1,
                          original_person_id=p.id, actual_person_id=p.id))
    await session.commit()

    resp = await client.get("/api/v1/dashboard", headers=_auth(p.id, Role.operator, r.id))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["today_shifts"]) == 1
    assert body["my_upcoming"][0]["duty_shift_id"] == body["today_shifts"][0]["duty_shift_id"]
    assert body["pending"]["leaves"] == 0
    assert body["unread_messages"] == 0


async def test_extend_all_rooms_grows_window(session):
    st = Station(name="台B"); session.add(st); await session.flush()
    r = Room(station_id=st.id, name="调频"); session.add(r); await session.flush()
    p = Person(room_id=r.id, name="赵磊"); session.add(p); await session.flush()
    sh = ShiftDefinition(room_id=r.id, name="白班", start_time=time(8, 0), end_time=time(16, 0), required_count=1)
    session.add(sh); await session.flush()
    tpl = CycleTemplate(room_id=r.id, version=1, cycle_days=1, effective_from=date.today())
    session.add(tpl); await session.flush()
    session.add(CycleTemplateSlot(template_id=tpl.id, day_index=1, shift_def_id=sh.id, person_id=p.id, slot_index=0))
    await session.commit()

    total = await extend_all_rooms(session, date.today(), date.today() + timedelta(days=9))
    await session.commit()
    assert total == 10
```

Run: `pytest tests/test_dashboard_scheduler.py -v`
Expected: `2 passed`。（测试不经过 HTTP lifespan，调度器不会真实启动。）

- [ ] **Step 6: Commit**

```bash
git add backend && git commit -m "feat(backend): dashboard overview and daily roster extension job"
```

## Task 20: 小程序登录绑定、演示数据与系统管理

**Files:**
- Create: `backend/app/schemas/miniapp.py`
- Create: `backend/app/schemas/system.py`
- Create: `backend/app/api/v1/miniapp_auth.py`
- Create: `backend/app/api/v1/system.py`
- Create: `backend/app/seeds/__init__.py`
- Create: `backend/app/seeds/demo.py`
- Modify: `backend/app/main.py`（注册路由）
- Test: `backend/tests/test_miniapp_system.py`

- [ ] **Step 1: 写小程序出入参**

`backend/app/schemas/miniapp.py`
```python
from pydantic import BaseModel, Field


class BindIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class MiniappLoginOut(BaseModel):
    status: str
    access_token: str | None = None
    refresh_token: str | None = None
    person_id: int | None = None
    role: str | None = None
    room_id: int | None = None
```

`backend/app/schemas/system.py`
```python
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class HolidayIn(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=50)
    type: str = "holiday"


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holiday_date: date
    name: str
    type: str
```

- [ ] **Step 2: 写小程序认证路由（openid 绑定）**

`backend/app/api/v1/miniapp_auth.py`
```python
import random
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person
from app.core.errors import AppError
from app.core.security import create_access_token, create_refresh_token
from app.db.session import get_session
from app.models import MiniappBindCode, Person
from app.models.enums import PersonStatus
from app.schemas.miniapp import BindIn, MiniappLoginOut

router = APIRouter(prefix="/auth/miniapp", tags=["auth-miniapp"])


def _token_out(person: Person) -> MiniappLoginOut:
    return MiniappLoginOut(
        status="ok",
        access_token=create_access_token(person.id, person.role.value, person.room_id),
        refresh_token=create_refresh_token(person.id),
        person_id=person.id, role=person.role.value, room_id=person.room_id,
    )


@router.post("/bind-code")
async def create_bind_code(db: AsyncSession = Depends(get_session),
                           actor: Person = Depends(get_current_person)) -> dict:
    await db.execute(
        update(MiniappBindCode)
        .where(MiniappBindCode.person_id == actor.id, MiniappBindCode.used.is_(False))
        .values(used=True)
    )
    code = f"{random.randint(0, 999999):06d}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    db.add(MiniappBindCode(person_id=actor.id, code=code, expires_at=expires))
    await db.commit()
    return {"code": code, "expires_at": expires.isoformat()}


@router.post("/bind", response_model=MiniappLoginOut)
async def bind(body: BindIn, x_wx_openid: str | None = Header(default=None, alias="X-WX-OPENID"),
               db: AsyncSession = Depends(get_session)) -> MiniappLoginOut:
    if not x_wx_openid:
        raise AppError("missing_openid", "缺少微信身份，请从小程序内访问", 400)
    row = (await db.execute(
        select(MiniappBindCode)
        .where(MiniappBindCode.code == body.code, MiniappBindCode.used.is_(False))
        .order_by(MiniappBindCode.id.desc())
    )).scalars().first()
    if row is None:
        raise AppError("invalid_code", "绑定码无效", 400)
    if row.expires_at <= datetime.now(timezone.utc):
        raise AppError("code_expired", "绑定码已过期", 400)
    person = await db.get(Person, row.person_id)
    if person is None or person.status != PersonStatus.active:
        raise AppError("account_disabled", "账号不可用", 403)
    taken = (await db.execute(
        select(Person.id).where(Person.openid == x_wx_openid, Person.id != person.id)
    )).scalar_one_or_none()
    if taken is not None:
        raise AppError("openid_taken", "该微信已绑定其他账号", 409)
    person.openid = x_wx_openid
    row.used = True
    await db.commit()
    await db.refresh(person)
    return _token_out(person)


@router.post("/login", response_model=MiniappLoginOut)
async def login(x_wx_openid: str | None = Header(default=None, alias="X-WX-OPENID"),
                db: AsyncSession = Depends(get_session)) -> MiniappLoginOut:
    if not x_wx_openid:
        raise AppError("missing_openid", "缺少微信身份，请从小程序内访问", 400)
    person = (await db.execute(
        select(Person).where(Person.openid == x_wx_openid)
    )).scalar_one_or_none()
    if person is None or person.status != PersonStatus.active:
        return MiniappLoginOut(status="unbound")
    return _token_out(person)
```

- [ ] **Step 3: 写演示数据种子**

`backend/app/seeds/__init__.py`（空文件）

`backend/app/seeds/demo.py`
```python
from datetime import date, time, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import CycleTemplate, CycleTemplateSlot, Person, Room, ShiftDefinition, Station
from app.models.enums import Role
from app.services.roster import expand_roster

_TABLES = [
    "audit_logs", "messages", "duty_logs", "miniapp_bind_codes", "coverages",
    "swap_items", "swap_requests", "substitute_requests", "leave_request_items",
    "leave_requests", "duty_shifts", "cycle_template_slots", "cycle_templates",
    "shift_definitions", "persons", "rooms", "stations", "holidays",
]


async def reset_demo(db: AsyncSession) -> dict:
    """清空并重建一套演示数据；调用方负责 commit。"""
    await db.execute(text("TRUNCATE " + ", ".join(_TABLES) + " RESTART IDENTITY CASCADE"))
    await db.flush()

    station = Station(name="重庆广播发射台")
    db.add(station)
    await db.flush()
    room = Room(station_id=station.id, name="中波机房")
    db.add(room)
    await db.flush()

    admin = Person(name="系统管理员", role=Role.admin, username="admin",
                   password_hash=hash_password("admin123"))
    director = Person(room_id=room.id, name="张建国", role=Role.director, username="director",
                      password_hash=hash_password("123456"), phone="13800000001")
    ops = [
        Person(room_id=room.id, name="李强", role=Role.operator, employee_no="E001",
               username="operator1", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="王芳", role=Role.operator, employee_no="E002",
               username="operator2", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="赵磊", role=Role.operator, employee_no="E003",
               username="operator3", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="陈静", role=Role.maintenance, employee_no="M001",
               username="maintainer", password_hash=hash_password("123456")),
    ]
    db.add_all([admin, director, *ops])
    await db.flush()

    shifts = [
        ShiftDefinition(room_id=room.id, name="早班", start_time=time(0, 0), end_time=time(8, 0),
                        required_count=1, color="#409eff"),
        ShiftDefinition(room_id=room.id, name="中班", start_time=time(8, 0), end_time=time(16, 0),
                        required_count=1, color="#67c23a"),
        ShiftDefinition(room_id=room.id, name="晚班", start_time=time(16, 0), end_time=time(23, 59),
                        required_count=1, color="#e6a23c"),
    ]
    db.add_all(shifts)
    await db.flush()

    template = CycleTemplate(room_id=room.id, version=1, cycle_days=3, effective_from=date.today(),
                             created_by=director.id)
    db.add(template)
    await db.flush()
    for day_index in range(1, 4):
        for idx, shift in enumerate(shifts):
            db.add(CycleTemplateSlot(
                template_id=template.id, day_index=day_index, shift_def_id=shift.id,
                person_id=ops[(day_index - 1 + idx) % len(ops)].id, slot_index=0,
            ))
    await db.flush()

    today = date.today()
    await expand_roster(db, room.id, today, today + timedelta(days=90))

    return {
        "station_id": station.id, "room_id": room.id, "admin_id": admin.id,
        "accounts": [
            {"username": "admin", "password": "admin123", "role": "admin"},
            {"username": "director", "password": "123456", "role": "director"},
            {"username": "operator1", "password": "123456", "role": "operator"},
            {"username": "operator2", "password": "123456", "role": "operator"},
            {"username": "operator3", "password": "123456", "role": "operator"},
            {"username": "maintainer", "password": "123456", "role": "maintenance"},
        ],
    }
```

- [ ] **Step 4: 写系统管理路由并注册**

`backend/app/api/v1/system.py`
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.db.session import get_session
from app.models import Holiday, Person
from app.models.enums import Role
from app.schemas.system import HolidayIn, HolidayOut
from app.seeds.demo import reset_demo
from app.services.audit import write_audit

router = APIRouter(prefix="/system", tags=["system"])


@router.post("/reset-demo")
async def reset_demo_endpoint(db: AsyncSession = Depends(get_session),
                              _: Person = Depends(require_roles(Role.admin))) -> dict:
    result = await reset_demo(db)
    write_audit(db, result["admin_id"], "system.reset_demo", None, "system", None)
    await db.commit()
    return result


@router.get("/holidays", response_model=list[HolidayOut])
async def list_holidays(db: AsyncSession = Depends(get_session),
                        _: Person = Depends(get_current_person)) -> list[Holiday]:
    rows = (await db.execute(select(Holiday).order_by(Holiday.holiday_date))).scalars().all()
    return list(rows)


@router.post("/holidays", response_model=HolidayOut, status_code=201)
async def create_holiday(body: HolidayIn, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(require_roles(Role.admin))) -> Holiday:
    holiday = Holiday(**body.model_dump())
    db.add(holiday)
    write_audit(db, actor.id, "holiday.create", None, "holiday", None, body.model_dump(mode="json"))
    await db.commit()
    await db.refresh(holiday)
    return holiday
```

`backend/app/main.py` 末尾追加：
```python
from app.api.v1 import miniapp_auth as miniapp_auth_router  # noqa: E402
from app.api.v1 import system as system_router  # noqa: E402

app.include_router(miniapp_auth_router.router, prefix="/api/v1")
app.include_router(system_router.router, prefix="/api/v1")
```

- [ ] **Step 5: 写测试**

`backend/tests/test_miniapp_system.py`
```python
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
```

- [ ] **Step 6: 跑测试并提交**

Run: `pytest tests/test_miniapp_system.py -v`
Expected: `3 passed`。

```bash
git add backend && git commit -m "feat(backend): miniapp openid binding, demo seed and system admin"
```

---

## Task 21: Alembic 迁移与后端镜像

**Files:**
- Create: `backend/alembic.ini`、`backend/alembic/env.py`（由 `alembic init -t async` 生成后改写）
- Create: `backend/alembic/versions/<rev>_init_schema.py`（autogenerate 生成）
- Create: `backend/Dockerfile`
- Create: `backend/.dockerignore`

- [ ] **Step 1: 初始化 Alembic（异步模板）**

Run:
```bash
cd backend
alembic init -t async alembic
```
Expected: 生成 `alembic.ini` 与 `alembic/env.py`、`alembic/versions/`。

- [ ] **Step 2: 改写 env.py 使用应用配置与模型元数据**

将 `backend/alembic/env.py` 整体替换为：
```python
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.models  # noqa: F401  确保模型注册到 metadata
from app.core.config import settings
from app.db.base import Base

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.", poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: 生成并应用初始迁移**

Run:
```bash
alembic revision --autogenerate -m "init schema"
alembic upgrade head
```
Expected: `versions/` 下生成一个迁移文件，`upgrade head` 成功；`psql` 中可见全部表。

- [ ] **Step 4: 写 Dockerfile**

`backend/Dockerfile`
```dockerfile
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install .

COPY alembic.ini ./
COPY alembic ./alembic

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"]
```

`backend/.dockerignore`
```
.venv
__pycache__
*.pyc
.pytest_cache
tests
.env
```

- [ ] **Step 5: 全量测试并提交**

Run: `pytest -v`
Expected: 全部通过（自 Task 1 起累计约 40+ 用例，无失败）。

```bash
git add backend && git commit -m "chore(backend): alembic migrations and production dockerfile"
```

---

## 后端计划完成检查

- [ ] 所有任务均可独立执行并附带可运行测试；
- [ ] 迁移可自动生成，容器启动自动 `alembic upgrade head`；
- [ ] 权限：跨机房、非本人单据、非管理员操作均由服务端拒绝。
