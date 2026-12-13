# 请假全流程打通 · 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把请假从「能点通」做成可追踪、可指派/改派、可撤回/作废、全节点有通知的完整闭环，并补齐移动端审批台与日历锁班提示。

**Architecture:** 后端在现有 `leave` / `coverage` / `roster` 服务上补事件表、状态机分支、时间校验和 DTO 聚合；前端新增统一的请假详情页，审批台与列表改为「读列表 + 进详情操作」，日历/气泡按 `leave_status` 做锁班展示。

**Tech Stack:** FastAPI + SQLAlchemy(async) + Alembic + PostgreSQL；Vue 3 + TypeScript + Element Plus + Vite；pytest + httpx。

---

## 文件结构与职责

### 后端

| 文件 | 责任 |
|---|---|
| `backend/app/models/enums.py` | `LeaveStatus.withdraw_pending` |
| `backend/app/models/entities.py` | `LeaveRequest.reject_reason`、`LeaveEvent` |
| `backend/app/models/__init__.py` | 导出 `LeaveEvent` |
| `backend/alembic/versions/b1a5e11e0003_leave_flow.py` | 枚举值、列、事件表与索引 |
| `backend/app/services/leave.py` | 时间判定、事件、主任查询、进度推导、回退清 mark |
| `backend/app/services/coverage.py` | 指派/确认/拒绝/强制/撤销的校验、复用行、事件、通知、DTO |
| `backend/app/schemas/leave.py` | 列表/详情/驳回请求 schema |
| `backend/app/schemas/coverage.py` | `CoverageOut` 扩展、候选 coverage、失败项 |
| `backend/app/schemas/roster.py` | `leave_status` / `leave_id` |
| `backend/app/api/v1/leave.py` | 列表过滤、详情、驳回、撤回四接口、作废 |
| `backend/app/api/v1/coverage.py` | 候选与顶班接口返回 DTO |
| `backend/app/api/v1/roster.py` | 活动请假批量附加 |
| `backend/app/api/v1/messages.py` | `unread-count` |
| `backend/tests/test_leave.py`、`backend/tests/test_coverage.py` | 新增用例 |

### 前端

| 文件 | 责任 |
|---|---|
| `web/src/api/types.ts` | 请假详情、扩展 Coverage、Roster 锁班字段 |
| `web/src/api/endpoints.ts` | 详情、驳回原因、撤回四接口、未读数 |
| `web/src/utils/leave.ts` | 状态/事件/顶班状态中文文案 |
| `web/src/router/index.ts` | `leave-detail` 路由 |
| `web/src/views/LeaveDetailView.vue` | 新页面：进度、班次、时间线、按角色操作 |
| `web/src/views/ApprovalView.vue` | 重做：筛选 chip + 表格/卡片，进详情操作 |
| `web/src/views/LeavesView.vue` | 进度、状态、撤回分支、整行跳详情 |
| `web/src/views/LeaveApplyView.vue` | 提交后跳详情 |
| `web/src/views/ChangesView.vue` | 顶班卡展示日期/班次/替谁 |
| `web/src/views/DashboardView.vue` | 主任专属待办 |
| `web/src/views/MessagesView.vue` | leave 消息直达详情 |
| `web/src/views/SwapApplyView.vue` | 待审批请假不可选 |
| `web/src/components/RosterCell.vue`、`RosterDayList.vue` | 待审批「假」角标 |
| `web/src/components/ShiftPopover.vue` | 锁班状态与动作置灰 |
| `web/src/layouts/AppLayout.vue` | 未读数 badge 与铃铛 |

---

## Task 1: 数据模型与迁移

**Files:**
- Modify: `backend/app/models/enums.py:35-41`
- Modify: `backend/app/models/entities.py:1-13`、`backend/app/models/entities.py:139-150`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/b1a5e11e0003_leave_flow.py`

- [ ] **Step 1: 给枚举加 `withdraw_pending`**

把 `LeaveStatus` 改为：

```python
class LeaveStatus(str, enum.Enum):
    pending = "pending"
    awaiting_coverage = "awaiting_coverage"
    withdraw_pending = "withdraw_pending"
    approved = "approved"
    rejected = "rejected"
    withdrawn = "withdrawn"
    voided = "voided"
```

- [ ] **Step 2: 实体加 `reject_reason` 与 `LeaveEvent`**

`entities.py` 顶部 `from sqlalchemy import (...)` 增加 `func`：

```python
from sqlalchemy import (
    Boolean, Date, DateTime, Enum as SAEnum, ForeignKey, Integer, JSON, String, Text, Time,
    UniqueConstraint, func,
)
```

`LeaveRequest` 增加字段（放在 `approved_at` 之后）：

```python
    reject_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
```

文件末尾新增：

```python
class LeaveEvent(Base):
    __tablename__ = "leave_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
```

- [ ] **Step 3: 导出 `LeaveEvent`**

`models/__init__.py` 的 import 列表与 `__all__` 都加入 `LeaveEvent`。

- [ ] **Step 4: 写迁移**

```python
"""leave flow: reject reason + withdraw_pending + leave events

Revision ID: b1a5e11e0003
Revises: b1a5e11e0002
Create Date: 2026-12-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b1a5e11e0003"
down_revision: Union[str, Sequence[str], None] = "b1a5e11e0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE leavestatus ADD VALUE IF NOT EXISTS 'withdraw_pending'")
    op.add_column(
        "leave_requests",
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
    )
    op.create_table(
        "leave_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("leave_id", sa.Integer(), sa.ForeignKey("leave_requests.id"), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("persons.id"), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_leave_events_leave_id", "leave_events", ["leave_id"])


def downgrade() -> None:
    op.drop_index("ix_leave_events_leave_id", table_name="leave_events")
    op.drop_table("leave_events")
    op.drop_column("leave_requests", "reject_reason")
    # PostgreSQL 不支持直接删除枚举值，withdraw_pending 保留
```

- [ ] **Step 5: 校验模型可导入**

Run: `cd backend && python -c "import app.models; print(app.models.LeaveEvent.__tablename__)"`
Expected: `leave_events`

- [ ] **Step 6: 提交**

```bash
git add backend/app/models/enums.py backend/app/models/entities.py backend/app/models/__init__.py backend/alembic/versions/b1a5e11e0003_leave_flow.py
git commit -m "feat(leave): 撤回待审批状态、驳回原因与请假事件表"
```

---

## Task 2: 请假服务公共能力（时间、事件、主任、进度、回退）

**Files:**
- Modify: `backend/app/services/leave.py`

- [ ] **Step 1: 调整 imports**

```python
from app.models import (
    Coverage, DutyShift, LeaveEvent, LeaveRequest, LeaveRequestItem, Message, Person,
    SubstituteRequest, SwapItem, SwapRequest,
)
from app.models.enums import (
    CoverageStatus, DutyMark, DutyStatus, LeaveStatus, Role, SubstituteStatus, SwapStatus,
)
```

- [ ] **Step 2: 用 `shift_started` 替换 `_started`**

```python
def shift_started(ds: DutyShift) -> bool:
    now = datetime.now(TZ)
    start = datetime.combine(ds.duty_date, ds.start_time, tzinfo=TZ)
    return now >= start
```

把文件内所有 `_started(` 改成 `shift_started(`。

- [ ] **Step 3: 新增事件、主任、进度、推导**

```python
def log_event(db: AsyncSession, leave_id: int, type_: str,
              actor_id: int | None = None, note: str | None = None) -> None:
    db.add(LeaveEvent(leave_id=leave_id, type=type_, actor_id=actor_id, note=note))


async def room_director_ids(db: AsyncSession, room_id: int) -> list[int]:
    rows = (await db.execute(
        select(Person.id).where(Person.room_id == room_id, Person.role == Role.director)
    )).scalars().all()
    return list(rows)


async def leave_progress(db: AsyncSession, leave: LeaveRequest) -> tuple[int, int]:
    """返回 (已覆盖班次数, 总班次数)。"""
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    covered = 0
    for item in items:
        ds = await db.get(DutyShift, item.duty_shift_id)
        if ds is not None and ds.status == DutyStatus.covered:
            covered += 1
    return covered, len(items)


async def derive_status(db: AsyncSession, leave: LeaveRequest) -> LeaveStatus:
    """撤回被拒绝/本人撤销时，恢复状态由数据推导。"""
    covered, total = await leave_progress(db, leave)
    if total and covered == total:
        return LeaveStatus.approved
    return LeaveStatus.awaiting_coverage
```

- [ ] **Step 4: 回退清 `mark` 并返回未回退清单**

把 `rollback_unstarted` 整体替换为：

```python
async def rollback_unstarted(db: AsyncSession, leave: LeaveRequest) -> list[str]:
    """撤回/作废：仅回退未开始班次——撤销顶班任务、排班行恢复 scheduled、清 mark。"""
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    skipped: list[str] = []
    for item in items:
        ds = await db.get(DutyShift, item.duty_shift_id)
        if ds is None:
            continue
        if shift_started(ds):
            skipped.append(f"{ds.duty_date} {ds.shift_name}")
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
        ds.mark = DutyMark.none
    await db.flush()
    return skipped
```

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/leave.py
git commit -m "feat(leave): 时间判定、事件日志、进度推导与回退清 mark"
```

---

## Task 3: 请假列表聚合与详情接口

**Files:**
- Modify: `backend/app/schemas/leave.py`
- Modify: `backend/app/api/v1/leave.py:20-61`
- Test: `backend/tests/test_leave.py`

- [ ] **Step 1: 扩展 schema**

`schemas/leave.py` 追加：

```python
from datetime import date, datetime

from pydantic import BaseModel, Field


class LeaveRejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


class LeaveItemDetailOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str
    start_time: str
    end_time: str
    started: bool
    coverage_id: int | None
    coverage_status: str | None
    assignee_id: int | None
    assignee_name: str | None
    forced: bool


class LeaveEventOut(BaseModel):
    id: int
    type: str
    actor_id: int | None
    actor_name: str | None
    note: str | None
    created_at: datetime


class LeaveDetailOut(BaseModel):
    id: int
    person_id: int
    person_name: str
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    reject_reason: str | None
    approved_at: datetime | None
    created_at: datetime | None
    total_shifts: int
    covered_shifts: int
    items: list[LeaveItemDetailOut]
    events: list[LeaveEventOut]
```

并把 `LeaveOut` 替换为：

```python
class LeaveOut(BaseModel):
    id: int
    person_id: int
    person_name: str
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    reject_reason: str | None
    total_shifts: int
    covered_shifts: int
    created_at: datetime | None
    items: list[LeaveItemOut]
```

- [ ] **Step 2: 写失败用例（列表聚合）**

在 `tests/test_leave.py` 追加：

```python
async def test_leave_list_aggregates_progress(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.get("/api/v1/leaves", headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    target = next(x for x in resp.json() if x["id"] == lid)
    assert target["person_name"] == "李强"
    assert target["total_shifts"] == 1
    assert target["covered_shifts"] == 0
    assert target["reject_reason"] is None


async def test_leave_detail_has_items_and_events(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.get(f"/api/v1/leaves/{lid}", headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"][0]["duty_shift_id"] == ds.id
    assert body["items"][0]["started"] is False
    assert body["items"][0]["coverage_status"] is None
    assert body["total_shifts"] == 1
```

- [ ] **Step 3: 运行确认失败**

Run: `cd backend && pytest tests/test_leave.py -q -k "aggregates or detail_has"`
Expected: FAIL（`covered_shifts` / 404）

- [ ] **Step 4: 实现列表聚合与详情**

在 `api/v1/leave.py` 中，把 `_to_out` 替换为批量构造函数，并新增详情接口。完整代码：

```python
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import (
    Coverage, DutyShift, LeaveEvent, LeaveRequest, LeaveRequestItem, Person,
)
from app.models.enums import CoverageStatus, LeaveStatus, Role
from app.schemas.leave import (
    LeaveCreateIn, LeaveDetailOut, LeaveEventOut, LeaveItemDetailOut, LeaveItemOut,
    LeaveOptionOut, LeaveOut, LeaveRejectIn,
)
from app.services.audit import write_audit
from app.services.leave import (
    create_leave, derive_status, leave_options, log_event, notify, rollback_unstarted,
    room_director_ids, shift_started,
)

router = APIRouter(prefix="/leaves", tags=["leaves"])
director = require_roles(Role.director)


async def _items_by_leave(db: AsyncSession, leave_ids: list[int]):
    if not leave_ids:
        return {}, {}
    rows = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id.in_(leave_ids))
    )).scalars().all()
    shift_ids = {r.duty_shift_id for r in rows}
    shifts = {
        ds.id: ds for ds in (await db.execute(
            select(DutyShift).where(DutyShift.id.in_(shift_ids))
        )).scalars().all()
    } if shift_ids else {}
    grouped: dict[int, list[LeaveRequestItem]] = {}
    for r in rows:
        grouped.setdefault(r.leave_request_id, []).append(r)
    return grouped, shifts


def _shift_key(shift_by_id: dict[int, DutyShift], row: LeaveRequestItem):
    ds = shift_by_id.get(row.duty_shift_id)
    if ds is None:
        return (date.max, datetime.min.time())
    return (ds.duty_date, ds.start_time)


async def _names(db: AsyncSession, person_ids: set[int]) -> dict[int, str]:
    if not person_ids:
        return {}
    return dict((await db.execute(
        select(Person.id, Person.name).where(Person.id.in_(person_ids))
    )).all())


async def _to_out_many(db: AsyncSession, leaves: list[LeaveRequest]) -> list[LeaveOut]:
    grouped, shift_by_id = await _items_by_leave(db, [lv.id for lv in leaves])
    names = await _names(db, {lv.person_id for lv in leaves})
    out: list[LeaveOut] = []
    for lv in leaves:
        items = []
        covered = 0
        for row in sorted(grouped.get(lv.id, []), key=lambda r: _shift_key(shift_by_id, r)):
            ds = shift_by_id.get(row.duty_shift_id)
            if ds is None:
                continue
            if ds.status.value == "covered":
                covered += 1
            items.append(LeaveItemOut(duty_shift_id=ds.id, duty_date=ds.duty_date,
                                      shift_name=ds.shift_name))
        out.append(LeaveOut(
            id=lv.id, person_id=lv.person_id, person_name=names.get(lv.person_id, ""),
            leave_type=lv.leave_type, reason=lv.reason,
            date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value,
            reject_reason=lv.reject_reason, total_shifts=len(items),
            covered_shifts=covered, created_at=lv.created_at, items=items,
        ))
    return out
```

> 注：`_to_out_many` 的排序 key 用了 `date.max` 兜底，若班次缺失不会抛异常。

> 注：`/options` 接口保持原样且必须位于 `@router.get("/{leave_id}")` 之前，避免路径参数吞掉 `options`。

列表接口：

```python
@router.get("", response_model=list[LeaveOut])
async def list_mine(status: str | None = None,
                    db: AsyncSession = Depends(get_session),
                    person: Person = Depends(get_current_person)):
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc())
    if person.role != Role.admin:
        stmt = stmt.where(LeaveRequest.room_id == person.room_id)
    if person.role == Role.operator:
        stmt = stmt.where(LeaveRequest.person_id == person.id)
    if status:
        wanted = []
        for raw in status.split(","):
            raw = raw.strip()
            if not raw:
                continue
            try:
                wanted.append(LeaveStatus(raw))
            except ValueError:
                raise AppError("bad_status", f"未知状态：{raw}", 400)
        if wanted:
            stmt = stmt.where(LeaveRequest.status.in_(wanted))
    rows = (await db.execute(stmt)).scalars().all()
    return await _to_out_many(db, list(rows))
```

创建接口结尾改为返回批量构造结果：

```python
@router.post("", response_model=LeaveOut, status_code=201)
async def create(body: LeaveCreateIn, db: AsyncSession = Depends(get_session),
                 person: Person = Depends(get_current_person)):
    if person.role != Role.operator:
        raise AppError("forbidden", "仅值机员可发起请假", 403)
    lv = await create_leave(db, person, body.leave_type, body.reason,
                            body.shift_ids, body.date_from, body.date_to)
    log_event(db, lv.id, "submit", person.id)
    for did in await room_director_ids(db, lv.room_id):
        await notify(db, did, "leave_submitted", "新的请假申请",
                     f"{person.name} 提交了 {lv.date_from} 至 {lv.date_to} 的请假，请审批",
                     "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]
```

详情接口（放在 `@router.get("")` 之后）：

```python
@router.get("/{leave_id}", response_model=LeaveDetailOut)
async def detail(leave_id: int, db: AsyncSession = Depends(get_session),
                 person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if person.role == Role.operator and lv.person_id != person.id:
        raise AppError("forbidden", "无权查看他人请假", 403)
    if person.role == Role.director and lv.room_id != person.room_id:
        raise AppError("forbidden", "无权查看其他机房请假", 403)

    grouped, shift_by_id = await _items_by_leave(db, [lv.id])
    rows = sorted(grouped.get(lv.id, []), key=lambda r: _shift_key(shift_by_id, r))
    coverages = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == lv.id).order_by(Coverage.id)
    )).scalars().all()
    latest: dict[int, Coverage] = {}
    for c in coverages:
        latest[c.duty_shift_id] = c

    events = (await db.execute(
        select(LeaveEvent).where(LeaveEvent.leave_id == lv.id)
        .order_by(LeaveEvent.created_at, LeaveEvent.id)
    )).scalars().all()
    person_ids = {lv.person_id}
    person_ids.update(c.assignee_id for c in latest.values())
    person_ids.update(e.actor_id for e in events if e.actor_id)
    names = await _names(db, person_ids)

    items = []
    covered = 0
    for row in rows:
        ds = shift_by_id.get(row.duty_shift_id)
        if ds is None:
            continue
        cov = latest.get(ds.id)
        if ds.status.value == "covered":
            covered += 1
        items.append(LeaveItemDetailOut(
            duty_shift_id=ds.id, duty_date=ds.duty_date, shift_name=ds.shift_name,
            start_time=ds.start_time.strftime("%H:%M"), end_time=ds.end_time.strftime("%H:%M"),
            started=shift_started(ds),
            coverage_id=cov.id if cov else None,
            coverage_status=cov.status.value if cov else None,
            assignee_id=cov.assignee_id if cov else None,
            assignee_name=names.get(cov.assignee_id) if cov else None,
            forced=bool(cov.forced) if cov else False,
        ))

    return LeaveDetailOut(
        id=lv.id, person_id=lv.person_id, person_name=names.get(lv.person_id, ""),
        leave_type=lv.leave_type, reason=lv.reason,
        date_from=lv.date_from, date_to=lv.date_to, status=lv.status.value,
        reject_reason=lv.reject_reason, approved_at=lv.approved_at, created_at=lv.created_at,
        total_shifts=len(items), covered_shifts=covered, items=items,
        events=[
            LeaveEventOut(id=e.id, type=e.type, actor_id=e.actor_id,
                          actor_name=names.get(e.actor_id) if e.actor_id else None,
                          note=e.note, created_at=e.created_at)
            for e in events
        ],
    )
```

- [ ] **Step 5: 运行用例**

Run: `cd backend && pytest tests/test_leave.py -q -k "aggregates or detail_has"`
Expected: PASS

- [ ] **Step 6: 提交**

```bash
git add backend/app/schemas/leave.py backend/app/api/v1/leave.py backend/tests/test_leave.py
git commit -m "feat(leave): 列表聚合进度与请假详情接口"
```

---

## Task 4: 驳回必须填写原因

**Files:**
- Modify: `backend/app/api/v1/leave.py`（`reject`）
- Modify: `backend/tests/test_leave.py`（原驳回用例补 body）
- Modify: `backend/tests/test_messages_audit.py:26-33`、`backend/tests/test_messages_audit.py:48-51`

- [ ] **Step 1: 更新已有用例并新增校验用例**

`tests/test_messages_audit.py` 中两处驳回请求补 body：

```python
    resp = await client.post(f"/api/v1/leaves/{lv.id}/reject",
                             json={"reason": "当天人手不足"},
                             headers=_auth(d.id, Role.director, r.id))
```

```python
    await client.post(f"/api/v1/leaves/{lv.id}/reject",
                      json={"reason": "当天人手不足"},
                      headers=_auth(d.id, Role.director, r.id))
```

把 `test_director_rejects_leave` 的驳回请求改为：

```python
    resp = await client.post(
        f"/api/v1/leaves/{leave_id}/reject",
        json={"reason": "当天人手不足"},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["reject_reason"] == "当天人手不足"
```

追加：

```python
async def test_reject_reason_required(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    resp = await client.post(
        f"/api/v1/leaves/{lid}/reject",
        json={"reason": "   "},
        headers=_auth(d.id, Role.director, r.id),
    )
    assert resp.status_code == 400
```

- [ ] **Step 2: 运行确认失败**

Run: `cd backend && pytest tests/test_leave.py -q -k "reject"`
Expected: FAIL（422 或未写入原因）

- [ ] **Step 3: 实现驳回**

整体替换 `reject`：

```python
@router.post("/{leave_id}/reject", response_model=LeaveOut)
async def reject(leave_id: int, body: LeaveRejectIn,
                 db: AsyncSession = Depends(get_session),
                 actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    reason = body.reason.strip()
    if not reason or len(reason) > 200:
        raise AppError("bad_reason", "驳回原因需 1-200 字", 400)
    if lv.status != LeaveStatus.pending:
        raise AppError("bad_state", "仅待审批单可驳回", 409)
    lv.status = LeaveStatus.rejected
    lv.reject_reason = reason
    lv.approved_by = actor.id
    log_event(db, lv.id, "reject", actor.id, reason)
    await notify(db, lv.person_id, "leave_rejected", "请假被驳回",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）被驳回：{reason}",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.reject", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]
```

- [ ] **Step 4: 运行用例**

Run: `cd backend && pytest tests/test_leave.py -q -k "reject"`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/api/v1/leave.py backend/tests/test_leave.py backend/tests/test_messages_audit.py
git commit -m "feat(leave): 驳回必须填写原因并通知申请人"
```

---

## Task 5: 撤回四接口与作废通知

**Files:**
- Modify: `backend/app/api/v1/leave.py`（`withdraw`、`void`，新增三个撤回处理接口）
- Test: `backend/tests/test_leave.py`

- [ ] **Step 1: 写失败用例**

在 `tests/test_leave.py` 追加：

```python
async def _seed_with_director(session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    mt = Person(room_id=r.id, name="陈磊", role=Role.maintenance); session.add(mt); await session.flush()
    return r, op, d, mt, ds


async def test_withdraw_pending_then_agree(client, session):
    r, op, d, mt, ds = await _seed_with_director(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert assign.status_code == 200

    req = await client.post(f"/api/v1/leaves/{lid}/withdraw",
                            headers=_auth(op.id, Role.operator, r.id))
    assert req.status_code == 200
    assert req.json()["status"] == "withdraw_pending"

    agree = await client.post(f"/api/v1/leaves/{lid}/withdraw/agree",
                              headers=_auth(d.id, Role.director, r.id))
    assert agree.status_code == 200
    assert agree.json()["status"] == "withdrawn"

    await session.refresh(ds)
    assert ds.status.value == "scheduled"
    assert ds.mark.value == "none"
    assert ds.leave_request_id is None


async def test_withdraw_cancel_restores_awaiting(client, session):
    r, op, d, mt, ds = await _seed_with_director(session)
    await session.commit()
    created = await client.post("/api/v1/leaves", json={
        "leave_type": "事假", "reason": "办事", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    lid = created.json()["id"]
    await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    await client.post(f"/api/v1/leaves/{lid}/withdraw", headers=_auth(op.id, Role.operator, r.id))
    resp = await client.post(f"/api/v1/leaves/{lid}/withdraw/cancel",
                             headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 200
    assert resp.json()["status"] == "awaiting_coverage"
```

- [ ] **Step 2: 运行确认失败**

Run: `cd backend && pytest tests/test_leave.py -q -k "withdraw"`
Expected: FAIL（404 / 状态仍为 awaiting_coverage）

- [ ] **Step 3: 实现撤回与作废**

整体替换 `withdraw` 与 `void`，并新增三个接口：

```python
@router.post("/{leave_id}/withdraw", response_model=LeaveOut)
async def withdraw(leave_id: int, db: AsyncSession = Depends(get_session),
                   person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中", 409)
    if lv.status == LeaveStatus.pending:
        lv.status = LeaveStatus.withdrawn
        log_event(db, lv.id, "withdraw", person.id)
        for did in await room_director_ids(db, lv.room_id):
            await notify(db, did, "leave_withdraw", "请假已撤回",
                         f"{person.name} 撤回了 {lv.date_from} 至 {lv.date_to} 的请假",
                         "leave", lv.id)
    elif lv.status in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        lv.status = LeaveStatus.withdraw_pending
        log_event(db, lv.id, "withdraw_request", person.id)
        for did in await room_director_ids(db, lv.room_id):
            await notify(db, did, "leave_withdraw_request", "请假撤回申请",
                         f"{person.name} 申请撤回 {lv.date_from} 至 {lv.date_to} 的请假，请处理",
                         "leave", lv.id)
    else:
        raise AppError("bad_state", "当前状态不可撤回", 409)
    write_audit(db, person.id, "leave.withdraw", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/agree", response_model=LeaveOut)
async def withdraw_agree(leave_id: int, db: AsyncSession = Depends(get_session),
                         actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    skipped = await rollback_unstarted(db, lv)
    lv.status = LeaveStatus.withdrawn
    note = "主任同意撤回" + (f"；未回退：{'、'.join(skipped)}" if skipped else "")
    log_event(db, lv.id, "withdraw_agree", actor.id, note)
    await notify(db, lv.person_id, "leave_withdraw_agreed", "撤回已通过",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）已撤回，未开始班次已恢复",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.withdraw_agree", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/reject", response_model=LeaveOut)
async def withdraw_reject(leave_id: int, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    lv.status = await derive_status(db, lv)
    log_event(db, lv.id, "withdraw_reject", actor.id)
    await notify(db, lv.person_id, "leave_withdraw_rejected", "撤回被拒绝",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）撤回申请被拒绝，请假继续有效",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.withdraw_reject", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/withdraw/cancel", response_model=LeaveOut)
async def withdraw_cancel(leave_id: int, db: AsyncSession = Depends(get_session),
                          person: Person = Depends(get_current_person)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv or lv.person_id != person.id:
        raise not_found("请假单不存在")
    if lv.status != LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "该单没有待处理的撤回申请", 409)
    lv.status = await derive_status(db, lv)
    log_event(db, lv.id, "withdraw_cancel", person.id)
    write_audit(db, person.id, "leave.withdraw_cancel", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]


@router.post("/{leave_id}/void", response_model=LeaveOut)
async def void(leave_id: int, db: AsyncSession = Depends(get_session),
               actor: Person = Depends(director)):
    lv = await db.get(LeaveRequest, leave_id)
    if not lv:
        raise not_found("请假单不存在")
    if lv.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if lv.status not in (LeaveStatus.awaiting_coverage, LeaveStatus.approved):
        raise AppError("bad_state", "仅顶班待确认/已生效可作废", 409)
    skipped = await rollback_unstarted(db, lv)
    lv.status = LeaveStatus.voided
    note = "主任作废" + (f"；未回退：{'、'.join(skipped)}" if skipped else "")
    log_event(db, lv.id, "void", actor.id, note)
    await notify(db, lv.person_id, "leave_voided", "请假已作废",
                 f"你的请假（{lv.date_from} 至 {lv.date_to}）已被主任作废，未开始班次已恢复",
                 "leave", lv.id)
    write_audit(db, actor.id, "leave.void", lv.room_id, "leave", lv.id)
    await db.commit()
    await db.refresh(lv)
    return (await _to_out_many(db, [lv]))[0]
```

- [ ] **Step 4: 运行用例**

Run: `cd backend && pytest tests/test_leave.py -q -k "withdraw"`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/api/v1/leave.py backend/tests/test_leave.py
git commit -m "feat(leave): 撤回待审批流程与作废回退通知"
```

---

## Task 6: 顶班服务的时间校验、复用行、事件与通知

**Files:**
- Modify: `backend/app/services/coverage.py`

- [ ] **Step 1: 调整 imports**

```python
from app.services.leave import (
    leave_progress, log_event, notify, room_director_ids, shift_started,
)
```

- [ ] **Step 2: 整体替换 `_finalize_if_done` 与 `_land`**

```python
async def _finalize_if_done(db: AsyncSession, leave: LeaveRequest, approved_by: int | None = None) -> bool:
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave.id)
    )).scalars().all()
    all_covered = bool(items)
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds is None or ds.status != DutyStatus.covered:
            all_covered = False
            break
    if all_covered:
        leave.status = LeaveStatus.approved
        leave.approved_at = datetime.now(timezone.utc)
        if approved_by is not None:
            leave.approved_by = approved_by
    return all_covered


async def _land(db: AsyncSession, cov: Coverage, ds: DutyShift, leave: LeaveRequest) -> bool:
    cov.status = CoverageStatus.effective
    cov.confirmed_at = datetime.now(timezone.utc)
    ds.actual_person_id = cov.assignee_id
    ds.status = DutyStatus.covered
    ds.mark = DutyMark.cover
    ds.coverage_id = cov.id
    return await _finalize_if_done(db, leave, approved_by=cov.assigned_by)
```

- [ ] **Step 3: 整体替换 `assign_one`**

```python
async def assign_one(db: AsyncSession, leave: LeaveRequest, ds: DutyShift, assignee_id: int,
                     actor: Person, forced: bool = False) -> Coverage:
    if leave.status not in (LeaveStatus.pending, LeaveStatus.awaiting_coverage):
        raise AppError("bad_state", "当前请假状态不可指派顶班", 409)
    belongs = (await db.execute(
        select(LeaveRequestItem).where(
            LeaveRequestItem.leave_request_id == leave.id,
            LeaveRequestItem.duty_shift_id == ds.id,
        )
    )).scalar_one_or_none()
    if belongs is None:
        raise AppError("not_in_leave", "该班次不属于此请假单", 400)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可指派顶班", 409)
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

    history = (await db.execute(
        select(Coverage).where(
            Coverage.duty_shift_id == ds.id,
            Coverage.status.in_((CoverageStatus.rejected, CoverageStatus.revoked)),
        ).order_by(Coverage.id.desc())
    )).scalars().first()
    if history is not None:
        cov = history
        cov.leave_request_id = leave.id
        cov.assignee_id = assignee_id
        cov.assigned_by = actor.id
        cov.forced = forced
        cov.confirmed_at = None
        cov.status = CoverageStatus.pending
    else:
        cov = Coverage(leave_request_id=leave.id, duty_shift_id=ds.id, assignee_id=assignee_id,
                       assigned_by=actor.id, forced=forced)
        db.add(cov)
        await db.flush()

    ds.status = DutyStatus.leave_pending
    ds.leave_request_id = leave.id
    leave.status = LeaveStatus.awaiting_coverage

    assignee = await db.get(Person, assignee_id)
    name = assignee.name if assignee else ""
    log_event(db, leave.id, "assign", actor.id, f"{ds.duty_date} {ds.shift_name} 指派 {name}")
    if forced:
        await _land(db, cov, ds, leave)
        log_event(db, leave.id, "force", actor.id, f"{ds.duty_date} {ds.shift_name} 强制 {name} 顶班")
        await notify(db, assignee_id, "coverage_forced", "顶班已强制生效",
                     f"{ds.duty_date} {ds.shift_name} 已由主任强制指派你顶班", "coverage", cov.id)
    else:
        await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                     f"{ds.duty_date} {ds.shift_name}"
                     f"（{ds.start_time.strftime('%H:%M')}-{ds.end_time.strftime('%H:%M')}）需要你顶班，请确认",
                     "coverage", cov.id)
    await db.flush()
    return cov
```

- [ ] **Step 4: 整体替换 `confirm`、`reject`、`reassign`、`force`、`revoke`**

```python
async def confirm(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可确认", 409)
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可确认", 403)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可确认", 409)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可确认", 409)
    was_approved = leave.status == LeaveStatus.approved
    approved_now = await _land(db, cov, ds, leave)
    log_event(db, leave.id, "confirm", actor.id,
              f"{ds.duty_date} {ds.shift_name} {actor.name} 确认顶班")
    applicant = await db.get(Person, leave.person_id)
    applicant_name = applicant.name if applicant else ""
    if approved_now and not was_approved:
        log_event(db, leave.id, "approved", cov.assigned_by, "全部班次已顶班")
        await notify(db, leave.person_id, "leave_approved", "请假已通过",
                     f"你的请假（{leave.date_from} 至 {leave.date_to}）已全部顶班，审批通过",
                     "leave", leave.id)
    else:
        covered, total = await leave_progress(db, leave)
        await notify(db, leave.person_id, "leave_progress", "顶班进度更新",
                     f"{ds.duty_date} {ds.shift_name} 已由 {actor.name} 顶班，"
                     f"还剩 {total - covered} 个班次待指派", "leave", leave.id)
    for did in await room_director_ids(db, ds.room_id):
        await notify(db, did, "coverage_confirmed", "顶班已确认",
                     f"{applicant_name} 的 {ds.duty_date} {ds.shift_name} 已由 {actor.name} 确认顶班",
                     "leave", leave.id)
    await db.flush()


async def reject(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.assignee_id != actor.id:
        raise AppError("forbidden", "仅被指派人可拒绝", 403)
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "该任务不可拒绝", 409)
    cov.status = CoverageStatus.rejected
    ds = await db.get(DutyShift, cov.duty_shift_id)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    log_event(db, leave.id, "coverage_reject", actor.id,
              f"{ds.duty_date} {ds.shift_name} {actor.name} 拒绝顶班")
    for did in await room_director_ids(db, ds.room_id):
        await notify(db, did, "coverage_rejected", "顶班被拒绝",
                     f"{ds.duty_date} {ds.shift_name} 顶班被 {actor.name} 拒绝，请在详情页改派",
                     "leave", leave.id)
    await db.flush()


async def reassign(db: AsyncSession, cov: Coverage, assignee_id: int, actor: Person) -> None:
    if cov.status not in (CoverageStatus.pending, CoverageStatus.rejected):
        raise AppError("bad_state", "当前状态不可改派", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可改派", 409)
    if await has_time_conflict(db, assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段已有值班/顶班/请假", 409)
    cov.assignee_id = assignee_id
    cov.status = CoverageStatus.pending
    cov.forced = False
    cov.confirmed_at = None
    person = await db.get(Person, assignee_id)
    log_event(db, cov.leave_request_id, "reassign", actor.id,
              f"{ds.duty_date} {ds.shift_name} 改派 {person.name if person else ''}")
    await notify(db, assignee_id, "coverage_pending", "顶班待确认",
                 f"{ds.duty_date} {ds.shift_name}"
                 f"（{ds.start_time.strftime('%H:%M')}-{ds.end_time.strftime('%H:%M')}）需要你顶班，请确认",
                 "coverage", cov.id)
    await db.flush()


async def force(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.pending:
        raise AppError("bad_state", "仅待确认任务可强制生效", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可强制生效", 409)
    if await has_time_conflict(db, cov.assignee_id, ds):
        raise AppError("time_conflict", "候选人该时段冲突，不可强制", 409)
    cov.forced = True
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可强制生效", 409)
    was_approved = leave.status == LeaveStatus.approved
    approved_now = await _land(db, cov, ds, leave)
    log_event(db, cov.leave_request_id, "force", actor.id,
              f"{ds.duty_date} {ds.shift_name} 强制生效")
    await notify(db, cov.assignee_id, "coverage_forced", "顶班已强制生效",
                 f"{ds.duty_date} {ds.shift_name} 顶班已被主任强制生效", "coverage", cov.id)
    if approved_now and not was_approved:
        log_event(db, leave.id, "approved", cov.assigned_by, "全部班次已顶班")
        await notify(db, leave.person_id, "leave_approved", "请假已通过",
                     f"你的请假（{leave.date_from} 至 {leave.date_to}）已全部顶班，审批通过",
                     "leave", leave.id)
    await db.flush()


async def revoke(db: AsyncSession, cov: Coverage, actor: Person) -> None:
    if cov.status != CoverageStatus.effective:
        raise AppError("bad_state", "仅已生效顶班可撤销", 409)
    ds = await db.get(DutyShift, cov.duty_shift_id)
    if ds is None:
        raise AppError("not_found", "班次不存在", 404)
    if shift_started(ds):
        raise AppError("started", "班次已开始，不可撤销", 409)
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave.status == LeaveStatus.withdraw_pending:
        raise AppError("bad_state", "撤回申请处理中，暂不可撤销顶班", 409)
    cov.status = CoverageStatus.revoked
    ds.actual_person_id = ds.original_person_id
    ds.status = DutyStatus.leave_pending
    ds.mark = DutyMark.none
    ds.coverage_id = None
    if leave.status == LeaveStatus.approved:
        leave.status = LeaveStatus.awaiting_coverage
    log_event(db, cov.leave_request_id, "revoke", actor.id,
              f"{ds.duty_date} {ds.shift_name} 撤销顶班")
    await notify(db, cov.assignee_id, "coverage_revoked", "顶班已撤销",
                 f"{ds.duty_date} {ds.shift_name} 顶班已撤销", "coverage", cov.id)
    await db.flush()
```

- [ ] **Step 5: 新增 Coverage DTO 组装**

在文件末尾追加（`from datetime import date, datetime, timedelta, timezone` 已有）：

```python
async def coverage_dtos(db: AsyncSession, covs: list[Coverage]) -> list[dict]:
    if not covs:
        return []
    shift_ids = {c.duty_shift_id for c in covs}
    shifts = {
        s.id: s for s in (await db.execute(
            select(DutyShift).where(DutyShift.id.in_(shift_ids))
        )).scalars().all()
    }
    leave_ids = {c.leave_request_id for c in covs}
    leaves = {
        lv.id: lv for lv in (await db.execute(
            select(LeaveRequest).where(LeaveRequest.id.in_(leave_ids))
        )).scalars().all()
    }
    person_ids = {lv.person_id for lv in leaves.values()}
    names = dict((await db.execute(
        select(Person.id, Person.name).where(Person.id.in_(person_ids))
    )).all()) if person_ids else {}
    out: list[dict] = []
    for c in covs:
        ds = shifts.get(c.duty_shift_id)
        lv = leaves.get(c.leave_request_id)
        out.append({
            "id": c.id, "leave_request_id": c.leave_request_id,
            "duty_shift_id": c.duty_shift_id, "assignee_id": c.assignee_id,
            "assigned_by": c.assigned_by, "forced": c.forced,
            "status": c.status.value if c.status else "",
            "confirmed_at": c.confirmed_at,
            "duty_date": ds.duty_date if ds else None,
            "shift_name": ds.shift_name if ds else "",
            "start_time": ds.start_time.strftime("%H:%M") if ds else "",
            "end_time": ds.end_time.strftime("%H:%M") if ds else "",
            "leave_person_name": names.get(lv.person_id, "") if lv else "",
            "leave_type": lv.leave_type if lv else "",
        })
    return out
```

- [ ] **Step 6: 提交**

```bash
git add backend/app/services/coverage.py
git commit -m "feat(coverage): 时间校验、复用顶班行、事件与通知"
```

---

## Task 7: 顶班 schema、候选与接口返回 DTO

**Files:**
- Modify: `backend/app/schemas/coverage.py`
- Modify: `backend/app/api/v1/coverage.py`
- Test: `backend/tests/test_coverage.py`

- [ ] **Step 1: 写失败用例**

在 `tests/test_coverage.py` 追加：

```python
async def test_coverage_out_has_shift_and_leave_info(client, session):
    r, op, d, mt, ds = await _seed(session)
    await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    mine = await client.get("/api/v1/coverages/mine", headers=_auth(mt.id, Role.maintenance, r.id))
    item = mine.json()[0]
    assert item["id"] == cov_id
    assert item["duty_date"] == str(ds.duty_date)
    assert item["shift_name"] == "早班"
    assert item["leave_person_name"] == "李强"
    assert item["leave_type"] == "事假"


async def test_reassign_reuses_rejected_row(client, session):
    r, op, d, mt, ds = await _seed(session)
    mt2 = Person(room_id=r.id, name="王强", role=Role.maintenance)
    session.add(mt2); await session.flush(); await session.commit()
    leave = await _make_leave(client, r, op, ds)
    lid = leave.json()["id"]
    assign = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    cov_id = assign.json()["succeeded"][0]
    await client.post(f"/api/v1/coverages/{cov_id}/reject", headers=_auth(mt.id, Role.maintenance, r.id))
    again = await client.post(f"/api/v1/leaves/{lid}/coverages/batch-assign", json={
        "assignments": [{"duty_shift_id": ds.id, "assignee_id": mt2.id}],
    }, headers=_auth(d.id, Role.director, r.id))
    assert again.status_code == 200
    assert again.json()["succeeded"] == [cov_id]
```

- [ ] **Step 2: 运行确认失败**

Run: `cd backend && pytest tests/test_coverage.py -q -k "out_has or reuses"`
Expected: FAIL（缺字段 / 新增第二条顶班行）

- [ ] **Step 3: 扩展 schema**

`schemas/coverage.py` 中新增/替换：

```python
from datetime import date, datetime

from pydantic import BaseModel


class CoverageBriefOut(BaseModel):
    id: int
    assignee_id: int
    assignee_name: str
    status: str
    forced: bool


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
    coverage: CoverageBriefOut | None = None


class CoverageOut(BaseModel):
    id: int
    leave_request_id: int
    duty_shift_id: int
    assignee_id: int
    assigned_by: int
    forced: bool
    status: str
    confirmed_at: datetime | None
    duty_date: date | None
    shift_name: str
    start_time: str
    end_time: str
    leave_person_name: str
    leave_type: str
```

`AssignmentIn` / `BatchAssignIn` / `ReassignIn` 保持不变。

- [ ] **Step 4: 接口改用 DTO**

`api/v1/coverage.py`：

- imports 增加 `CoverageOut` 已存在；新增 `shift_started`：

```python
from app.services.leave import shift_started
```

- `candidates` 中跳过已开始班次并附加当前顶班信息：

```python
    coverages = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == leave_id).order_by(Coverage.id)
    )).scalars().all()
    latest: dict[int, Coverage] = {}
    for c in coverages:
        latest[c.duty_shift_id] = c
    assignee_ids = {c.assignee_id for c in latest.values()}
    names = dict((await db.execute(
        select(Person.id, Person.name).where(Person.id.in_(assignee_ids))
    )).all()) if assignee_ids else {}

    out = []
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds is None or ds.status.value == "covered" or shift_started(ds):
            continue
        cands = await svc.shift_candidates(db, ds)
        cov = latest.get(ds.id)
        brief = None
        if cov is not None:
            brief = CoverageBriefOut(
                id=cov.id, assignee_id=cov.assignee_id,
                assignee_name=names.get(cov.assignee_id, ""),
                status=cov.status.value, forced=cov.forced,
            )
        out.append(ShiftCandidatesOut(
            duty_shift_id=ds.id, duty_date=str(ds.duty_date), shift_name=ds.shift_name,
            candidates=[CandidateOut(**c) for c in cands], coverage=brief,
        ))
    return out
```

- `batch_assign` 失败项补日期班次：

```python
        except AppError as e:
            failed.append({
                "duty_shift_id": a.duty_shift_id,
                "duty_date": str(ds.duty_date) if ds else "",
                "shift_name": ds.shift_name if ds else "",
                "reason": e.detail.get("message"),
            })
```

- `leave_coverages` / `my_coverages` 返回 DTO：

```python
    rows = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == leave_id).order_by(Coverage.id)
    )).scalars().all()
    return [CoverageOut(**d) for d in await svc.coverage_dtos(db, list(rows))]
```

```python
    rows = (await db.execute(
        select(Coverage).where(Coverage.assignee_id == actor.id).order_by(Coverage.id.desc())
    )).scalars().all()
    return [CoverageOut(**d) for d in await svc.coverage_dtos(db, list(rows))]
```

- `reassign` / `confirm` / `reject` / `force` / `revoke` 的返回统一改为：

```python
    await db.commit()
    await db.refresh(cov)
    dto = (await svc.coverage_dtos(db, [cov]))[0]
    return CoverageOut(**dto)
```

- 主任接口补本机房校验。`reassign`、`force`、`revoke` 在加载 `cov` 后、调用服务前加：

```python
    leave = await db.get(LeaveRequest, cov.leave_request_id)
    if leave is None or leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
```

- imports 增加 `CoverageBriefOut`。

- [ ] **Step 5: 运行用例**

Run: `cd backend && pytest tests/test_coverage.py -q`
Expected: PASS

- [ ] **Step 6: 提交**

```bash
git add backend/app/schemas/coverage.py backend/app/api/v1/coverage.py backend/tests/test_coverage.py
git commit -m "feat(coverage): 顶班 DTO、候选当前顶班与失败项定位"
```

---

## Task 8: 排班返回活动请假状态

**Files:**
- Modify: `backend/app/schemas/roster.py`
- Modify: `backend/app/api/v1/roster.py`
- Test: `backend/tests/test_leave.py`

- [ ] **Step 1: 写失败用例**

追加：

```python
async def test_roster_marks_pending_leave(client, session):
    r, op, ds = await _seed_shift(session)
    await session.commit()
    resp = await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    assert resp.status_code == 201
    start = (date.today() + timedelta(days=1)).isoformat()
    end = (date.today() + timedelta(days=7)).isoformat()
    roster = await client.get("/api/v1/roster", params={"date_from": start, "date_to": end},
                              headers=_auth(op.id, Role.operator, r.id))
    item = next(x for x in roster.json() if x["id"] == ds.id)
    assert item["leave_status"] == "pending"
```

- [ ] **Step 2: 运行确认失败**

Run: `cd backend && pytest tests/test_leave.py -q -k "roster_marks"`
Expected: FAIL（KeyError / 无字段）

- [ ] **Step 3: schema 增加字段**

```python
    leave_status: str | None = None
    leave_id: int | None = None
```

- [ ] **Step 4: roster 批量附加**

在 `api/v1/roster.py` 顶部 imports 增加：

```python
from app.models import DutyShift, LeaveRequest, LeaveRequestItem, Person
from app.models.enums import DutyStatus, LeaveStatus, Role
```

新增 helper：

```python
async def _leave_map(db: AsyncSession, rows: list[DutyShift]) -> dict[int, tuple[str, int]]:
    ids = [r.id for r in rows]
    if not ids:
        return {}
    triples = (await db.execute(
        select(LeaveRequestItem.duty_shift_id, LeaveRequest.status, LeaveRequest.id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(
            LeaveRequestItem.duty_shift_id.in_(ids),
            LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.awaiting_coverage,
                                     LeaveStatus.approved)),
        )
    )).all()
    prio = {"pending": 1, "awaiting_coverage": 2, "approved": 3}
    best: dict[int, tuple[str, int]] = {}
    for shift_id, status, leave_id in triples:
        current = best.get(shift_id)
        if current is None or prio[status.value] > prio[current[0]]:
            best[shift_id] = (status.value, leave_id)
    return best
```

`get_roster` 与 `list_conflicts` 在构造返回前调用：

```python
    leave_map = await _leave_map(db, list(rows))
```

并在两个 dict 中加：

```python
            "leave_status": leave_map.get(ds.id, (None, None))[0],
            "leave_id": leave_map.get(ds.id, (None, None))[1],
```

- [ ] **Step 5: 运行用例**

Run: `cd backend && pytest tests/test_leave.py -q -k "roster_marks"`
Expected: PASS

- [ ] **Step 6: 提交**

```bash
git add backend/app/schemas/roster.py backend/app/api/v1/roster.py backend/tests/test_leave.py
git commit -m "feat(roster): 返回活动请假状态用于锁班与角标"
```

---

## Task 9: 未读数接口

**Files:**
- Modify: `backend/app/api/v1/messages.py`
- Test: `backend/tests/test_leave.py`

- [ ] **Step 1: 写失败用例**

追加：

```python
async def test_unread_count(client, session):
    r, op, ds = await _seed_shift(session)
    d = Person(room_id=r.id, name="张伟", role=Role.director); session.add(d); await session.flush()
    await session.commit()
    await client.post("/api/v1/leaves", json={
        "leave_type": "病假", "reason": "发烧", "shift_ids": [ds.id],
    }, headers=_auth(op.id, Role.operator, r.id))
    resp = await client.get("/api/v1/messages/unread-count",
                            headers=_auth(d.id, Role.director, r.id))
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1
```

- [ ] **Step 2: 运行确认失败**

Run: `cd backend && pytest tests/test_leave.py -q -k "unread_count"`
Expected: FAIL（404）

- [ ] **Step 3: 实现接口**

```python
from sqlalchemy import func, select, update
```

新增：

```python
@router.get("/unread-count")
async def unread_count(db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)) -> dict:
    count = (await db.execute(
        select(func.count(Message.id)).where(
            Message.person_id == actor.id, Message.is_read.is_(False))
    )).scalar_one()
    return {"count": count or 0}
```

- [ ] **Step 4: 运行用例**

Run: `cd backend && pytest tests/test_leave.py -q -k "unread_count"`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/api/v1/messages.py backend/tests/test_leave.py
git commit -m "feat(messages): 未读消息计数接口"
```

---

## Task 10: 后端回归

- [ ] **Step 1: 跑目标用例**

Run: `cd backend && pytest tests/test_leave.py tests/test_coverage.py -q`
Expected: 全部 PASS

- [ ] **Step 2: 跑全量并对比基线**

Run: `cd backend && pytest -q`
Expected: 不劣于基线（8 failed / 54 passed，且新增用例计入 passed）

- [ ] **Step 3: 提交（如有测试微调）**

```bash
git add backend/tests/test_leave.py backend/tests/test_coverage.py
git commit -m "test(leave): 请假全流程回归用例"
```

---

## Task 11: 前端类型、接口、文案与路由

**Files:**
- Modify: `web/src/api/types.ts`
- Modify: `web/src/api/endpoints.ts`
- Create: `web/src/utils/leave.ts`
- Modify: `web/src/router/index.ts`

- [ ] **Step 1: 扩展类型**

`types.ts` 把 `LeaveOut` 替换为：

```ts
export interface LeaveOut {
  id: number
  person_id: number
  person_name: string
  leave_type: string
  reason: string
  date_from: string
  date_to: string
  status: string
  reject_reason: string | null
  total_shifts: number
  covered_shifts: number
  created_at: string | null
  items: { duty_shift_id: number; duty_date: string; shift_name: string }[]
}

export interface LeaveDetailItem {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  started: boolean
  coverage_id: number | null
  coverage_status: string | null
  assignee_id: number | null
  assignee_name: string | null
  forced: boolean
}

export interface LeaveEvent {
  id: number
  type: string
  actor_id: number | null
  actor_name: string | null
  note: string | null
  created_at: string
}

export interface LeaveDetail {
  id: number
  person_id: number
  person_name: string
  leave_type: string
  reason: string
  date_from: string
  date_to: string
  status: string
  reject_reason: string | null
  approved_at: string | null
  created_at: string | null
  total_shifts: number
  covered_shifts: number
  items: LeaveDetailItem[]
  events: LeaveEvent[]
}
```

`CoverageOut` 替换为：

```ts
export interface CoverageOut {
  id: number
  leave_request_id: number
  duty_shift_id: number
  assignee_id: number
  assigned_by: number
  forced: boolean
  status: string
  confirmed_at: string | null
  duty_date: string | null
  shift_name: string
  start_time: string
  end_time: string
  leave_person_name: string
  leave_type: string
}
```

`ShiftCandidates` 增加 `coverage`：

```ts
export interface CoverageBrief {
  id: number
  assignee_id: number
  assignee_name: string
  status: string
  forced: boolean
}

export interface ShiftCandidates {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  candidates: Candidate[]
  coverage: CoverageBrief | null
}
```

`RosterItem` 增加：

```ts
  leave_status: string | null
  leave_id: number | null
```

- [ ] **Step 2: 新增接口**

`endpoints.ts` 替换请假相关与 messages 段：

```ts
  myLeaves: (status?: string) =>
    http.get<LeaveOut[]>('/leaves', { params: { status } }).then((r) => r.data),
  leaveDetail: (id: number) =>
    http.get<LeaveDetail>(`/leaves/${id}`).then((r) => r.data),
  withdrawLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/withdraw`).then((r) => r.data),
  agreeWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/agree`).then((r) => r.data),
  rejectWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/reject`).then((r) => r.data),
  cancelWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/cancel`).then((r) => r.data),
  rejectLeave: (id: number, reason: string) =>
    http.post<LeaveOut>(`/leaves/${id}/reject`, { reason }).then((r) => r.data),
  voidLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/void`).then((r) => r.data),
```

`batchAssign` 失败项类型改为：

```ts
  batchAssign: (leaveId: number, assignments: { duty_shift_id: number; assignee_id: number }[]) =>
    http.post<{ succeeded: number[]; failed: { duty_shift_id: number; duty_date?: string; shift_name?: string; reason: string }[] }>(
      `/leaves/${leaveId}/coverages/batch-assign`, { assignments },
    ).then((r) => r.data),
```

messages 段增加：

```ts
  unreadCount: () => http.get<{ count: number }>('/messages/unread-count').then((r) => r.data),
```

顶部 import 增加 `LeaveDetail`。

- [ ] **Step 3: 新增文案工具**

`web/src/utils/leave.ts`：

```ts
export type TagType = 'success' | 'info' | 'warning' | 'danger'

export const LEAVE_STATUS_TEXT: Record<string, string> = {
  pending: '待审批',
  awaiting_coverage: '待顶班',
  withdraw_pending: '撤回待审批',
  approved: '已生效',
  rejected: '已驳回',
  withdrawn: '已撤回',
  voided: '已作废',
}

export const LEAVE_STATUS_TAG: Record<string, TagType> = {
  pending: 'warning',
  awaiting_coverage: 'warning',
  withdraw_pending: 'warning',
  approved: 'success',
  rejected: 'danger',
  withdrawn: 'info',
  voided: 'info',
}

export const COVERAGE_STATUS_TEXT: Record<string, string> = {
  pending: '待确认',
  effective: '已确认',
  rejected: '被拒绝',
  revoked: '已撤销',
}

export const EVENT_TEXT: Record<string, string> = {
  submit: '提交请假',
  reject: '驳回请假',
  withdraw: '撤回请假',
  withdraw_request: '申请撤回',
  withdraw_agree: '同意撤回',
  withdraw_reject: '拒绝撤回',
  withdraw_cancel: '撤销撤回申请',
  void: '作废请假',
  assign: '指派顶班',
  reassign: '改派顶班',
  confirm: '确认顶班',
  force: '强制生效',
  revoke: '撤销顶班',
  coverage_reject: '拒绝顶班',
  approved: '请假通过',
}

export function leaveStatusText(status: string | null | undefined): string {
  if (!status) return ''
  return LEAVE_STATUS_TEXT[status] ?? status
}

export function coverageStatusText(status: string | null | undefined): string {
  if (!status) return '未指派'
  return COVERAGE_STATUS_TEXT[status] ?? status
}
```

- [ ] **Step 4: 加路由**

在 `leaves/apply` 之后加：

```ts
      { path: 'leaves/:id', name: 'leave-detail', component: () => import('@/views/LeaveDetailView.vue'), meta: { title: '请假详情', roles: ['operator', 'director', 'admin'] } },
```

- [ ] **Step 5: 类型检查**

Run: `cd web && npx vue-tsc --noEmit`
Expected: 新增类型本身不报错（`LeaveDetailView` 尚未创建时路由动态导入不阻塞 vue-tsc）

- [ ] **Step 6: 提交**

```bash
git add web/src/api/types.ts web/src/api/endpoints.ts web/src/utils/leave.ts web/src/router/index.ts
git commit -m "feat(web): 请假详情类型、接口与状态文案"
```

---

## Task 12: 请假详情页

**Files:**
- Create: `web/src/views/LeaveDetailView.vue`

- [ ] **Step 1: 新建页面**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { Candidate, LeaveDetail, ShiftCandidates } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { COVERAGE_STATUS_TEXT, EVENT_TEXT, LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const id = computed(() => Number(route.params.id))
const detail = ref<LeaveDetail | null>(null)
const candidates = ref<ShiftCandidates[]>([])
const loading = ref(false)
const busy = ref(false)
const chosen = ref<Record<number, number | null>>({})
const bulkAssignee = ref<number | null>(null)
const rejectVisible = ref(false)
const rejectReason = ref('')
const justSubmitted = computed(() => route.query.submitted === '1')

const status = computed(() => detail.value?.status ?? '')
const isApplicant = computed(() => detail.value?.person_id === auth.user?.id)
const isDirector = computed(() => auth.isDirector)
const canAssign = computed(() => isDirector.value && ['pending', 'awaiting_coverage'].includes(status.value))
const candidateMap = computed(() => new Map(candidates.value.map((c) => [c.duty_shift_id, c])))
const bulkCandidates = computed<Candidate[]>(() => {
  const map = new Map<number, Candidate>()
  for (const group of candidates.value) {
    for (const c of group.candidates) {
      const prev = map.get(c.person_id)
      if (!prev) map.set(c.person_id, { ...c })
      else if (c.conflict) prev.conflict = true
    }
  }
  return [...map.values()]
})
const pendingCount = computed(() => detail.value ? detail.value.total_shifts - detail.value.covered_shifts : 0)

const stepActive = computed(() => (status.value === 'approved' ? 3 : 1))
const stepStatus = computed(() =>
  ['rejected', 'withdrawn', 'voided'].includes(status.value) ? 'error' : 'process',
)

function fmtDate(value: string): string {
  return dayjs(value).format('YYYY-MM-DD')
}
function fmtTime(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}
function itemStatus(item: LeaveDetail['items'][number]): { text: string; type: 'success' | 'warning' | 'danger' | 'info' } {
  if (item.started && !item.coverage_status) return { text: '已开始', type: 'info' }
  if (!item.coverage_status) return { text: '未指派', type: 'info' }
  if (item.coverage_status === 'effective') return { text: '已确认', type: 'success' }
  if (item.coverage_status === 'rejected') return { text: '被拒绝', type: 'danger' }
  if (item.coverage_status === 'revoked') return { text: '已撤销', type: 'info' }
  return { text: '待确认', type: 'warning' }
}
function canOperateItem(item: LeaveDetail['items'][number]): boolean {
  return !item.started && item.coverage_status !== 'effective'
}

async function load(): Promise<void> {
  loading.value = true
  try {
    detail.value = await api.leaveDetail(id.value)
    chosen.value = {}
    candidates.value = canAssign.value ? await api.coverageCandidates(id.value) : []
  } finally {
    loading.value = false
  }
}

async function run(fn: () => Promise<unknown>, message: string): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    await fn()
    ElMessage.success(message)
    await load()
  } finally {
    busy.value = false
  }
}

async function assign(item: LeaveDetail['items'][number]): Promise<void> {
  const personId = chosen.value[item.duty_shift_id]
  if (!personId) {
    ElMessage.warning('请先选择顶班人')
    return
  }
  const result = await api.batchAssign(id.value, [{ duty_shift_id: item.duty_shift_id, assignee_id: personId }])
  if (result.failed.length) {
    ElMessage.warning(result.failed.map((f) => `${f.duty_date ?? ''} ${f.shift_name ?? ''}：${f.reason}`).join('；'))
  } else {
    ElMessage.success('已指派，等待顶班人确认')
  }
  await load()
}

async function assignAll(): Promise<void> {
  if (!bulkAssignee.value) {
    ElMessage.warning('请先选择顶班人')
    return
  }
  const assignments = (detail.value?.items ?? [])
    .filter((i) => !i.started && !i.coverage_id)
    .map((i) => ({ duty_shift_id: i.duty_shift_id, assignee_id: bulkAssignee.value as number }))
  if (!assignments.length) {
    ElMessage.info('没有待指派的班次')
    return
  }
  const result = await api.batchAssign(id.value, assignments)
  if (result.failed.length) {
    ElMessage.warning(result.failed.map((f) => `${f.duty_date ?? ''} ${f.shift_name ?? ''}：${f.reason}`).join('；'))
  } else {
    ElMessage.success('已批量指派')
  }
  await load()
}

async function reassign(item: LeaveDetail['items'][number]): Promise<void> {
  const personId = chosen.value[item.duty_shift_id]
  if (!personId || !item.coverage_id) {
    ElMessage.warning('请先选择新的顶班人')
    return
  }
  await run(() => api.reassign(item.coverage_id as number, personId), '已改派')
}

async function force(item: LeaveDetail['items'][number]): Promise<void> {
  if (!item.coverage_id) return
  await ElMessageBox.confirm('强制生效后顶班立即落地，确认？', '强制生效')
  await run(() => api.forceCoverage(item.coverage_id as number), '已强制生效')
}

async function revoke(item: LeaveDetail['items'][number]): Promise<void> {
  if (!item.coverage_id) return
  await ElMessageBox.confirm('撤销后该班次回到待指派，确认？', '撤销顶班')
  await run(() => api.revokeCoverage(item.coverage_id as number), '已撤销顶班')
}

async function withdraw(): Promise<void> {
  if (status.value === 'pending') {
    await ElMessageBox.confirm('确认撤回该请假？', '撤回请假')
    await run(() => api.withdrawLeave(id.value), '已撤回')
    return
  }
  await ElMessageBox.confirm('撤回需主任同意，确认提交撤回申请？', '申请撤回')
  await run(() => api.withdrawLeave(id.value), '撤回申请已提交')
}

async function agreeWithdraw(): Promise<void> {
  await ElMessageBox.confirm('同意后未开始班次将全部回退，确认？', '同意撤回')
  await run(() => api.agreeWithdrawLeave(id.value), '已同意撤回')
}

async function rejectWithdraw(): Promise<void> {
  await ElMessageBox.confirm('拒绝后请假继续有效，确认？', '拒绝撤回')
  await run(() => api.rejectWithdrawLeave(id.value), '已拒绝撤回')
}

async function cancelWithdraw(): Promise<void> {
  await run(() => api.cancelWithdrawLeave(id.value), '已撤销撤回申请')
}

async function voidLeave(): Promise<void> {
  await ElMessageBox.confirm('作废后未开始班次将回退，确认？', '作废请假')
  await run(() => api.voidLeave(id.value), '已作废')
}

async function submitReject(): Promise<void> {
  const reason = rejectReason.value.trim()
  if (!reason) {
    ElMessage.warning('请填写驳回原因')
    return
  }
  await run(() => api.rejectLeave(id.value, reason), '已驳回')
  rejectVisible.value = false
  rejectReason.value = ''
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="topbar">
      <el-button text @click="router.back()">← 返回</el-button>
      <span class="title">请假单 #{{ id }}</span>
      <el-tag v-if="detail" :type="LEAVE_STATUS_TAG[status] ?? 'info'">{{ leaveStatusText(status) }}</el-tag>
      <span v-if="detail" class="progress">已顶班 {{ detail.covered_shifts }}/{{ detail.total_shifts }}</span>
    </div>

    <el-alert v-if="justSubmitted" type="success" :closable="false" show-icon
              title="已提交，等待主任审批" class="notice" />

    <el-steps :active="stepActive" :status="stepStatus" align-center finish-status="success" class="steps">
      <el-step title="提交" />
      <el-step title="审批 / 顶班" />
      <el-step title="生效" />
    </el-steps>

    <div v-if="detail" class="grid">
      <el-card class="card">
        <template #header>班次明细</template>
        <div v-for="item in detail.items" :key="item.duty_shift_id" class="shift-row">
          <div class="shift-main">
            <div class="shift-title">{{ fmtDate(item.duty_date) }} {{ item.shift_name }}</div>
            <div class="shift-time">{{ item.start_time }} - {{ item.end_time }}</div>
            <div class="shift-status">
              <el-tag size="small" :type="itemStatus(item).type">{{ itemStatus(item).text }}</el-tag>
              <span v-if="item.assignee_name" class="assignee">顶班：{{ item.assignee_name }}</span>
              <span v-if="item.forced" class="forced">强制</span>
            </div>
          </div>
          <div v-if="canAssign && canOperateItem(item)" class="shift-ops">
            <el-select v-model="chosen[item.duty_shift_id]" size="small" placeholder="选择顶班人" style="width: 210px">
              <el-option
                v-for="c in candidateMap.get(item.duty_shift_id)?.candidates ?? []"
                :key="c.person_id"
                :label="`${c.name}（30天${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
                :value="c.person_id"
                :disabled="c.conflict"
              />
            </el-select>
            <el-button v-if="item.coverage_status === 'rejected'" size="small" type="primary"
                       :loading="busy" @click="reassign(item)">改派</el-button>
            <el-button v-else-if="!item.coverage_status" size="small" type="primary"
                       :loading="busy" @click="assign(item)">指派</el-button>
            <el-button v-if="item.coverage_status === 'pending'" size="small" type="warning"
                       :loading="busy" @click="force(item)">强制生效</el-button>
            <el-button v-if="item.coverage_status === 'pending'" size="small"
                       :loading="busy" @click="reassign(item)">改派</el-button>
            <el-button v-if="item.coverage_status === 'effective'" size="small" type="danger"
                       :loading="busy" @click="revoke(item)">撤销顶班</el-button>
          </div>
        </div>

        <div v-if="canAssign && detail.covered_shifts < detail.total_shifts" class="bulk">
          <span class="bulk-label">其余班次都指派给</span>
          <el-select v-model="bulkAssignee" size="small" placeholder="选择顶班人" style="width: 210px">
            <el-option
              v-for="c in bulkCandidates"
              :key="c.person_id"
              :label="`${c.name}（30天${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
              :value="c.person_id"
              :disabled="c.conflict"
            />
          </el-select>
          <el-button size="small" type="primary" :loading="busy" @click="assignAll">批量指派</el-button>
        </div>
      </el-card>

      <div class="side">
        <el-card class="card">
          <template #header>基本信息</template>
          <div class="info-row"><span>申请人</span><b>{{ detail.person_name }}</b></div>
          <div class="info-row"><span>类型</span><b>{{ detail.leave_type }}</b></div>
          <div class="info-row"><span>起止</span><b>{{ fmtDate(detail.date_from) }} ~ {{ fmtDate(detail.date_to) }}</b></div>
          <div class="info-row"><span>原因</span><b>{{ detail.reason }}</b></div>
          <div class="info-row"><span>提交</span><b>{{ fmtTime(detail.created_at) }}</b></div>
          <el-alert v-if="detail.reject_reason" type="error" :closable="false" show-icon
                    :title="`驳回原因：${detail.reject_reason}`" class="reject-note" />

          <div class="actions">
            <template v-if="isApplicant">
              <el-button v-if="status === 'pending'" type="danger" :loading="busy" @click="withdraw">撤回</el-button>
              <el-button v-else-if="['awaiting_coverage', 'approved'].includes(status)" :loading="busy"
                         @click="withdraw">申请撤回</el-button>
              <el-button v-else-if="status === 'withdraw_pending'" :loading="busy" @click="cancelWithdraw">
                撤销撤回申请
              </el-button>
              <span v-if="status === 'withdraw_pending'" class="hint">等待主任处理</span>
            </template>
            <template v-if="isDirector">
              <el-button v-if="status === 'pending'" type="danger" :loading="busy" @click="rejectVisible = true">
                驳回
              </el-button>
              <el-button v-if="['awaiting_coverage', 'approved'].includes(status)" type="warning"
                         :loading="busy" @click="voidLeave">作废</el-button>
              <template v-if="status === 'withdraw_pending'">
                <el-button type="primary" :loading="busy" @click="agreeWithdraw">同意撤回</el-button>
                <el-button :loading="busy" @click="rejectWithdraw">拒绝撤回</el-button>
              </template>
            </template>
            <span v-if="status === 'approved'" class="hint">全部班次已顶班</span>
            <span v-else-if="pendingCount > 0 && !canAssign" class="hint">还剩 {{ pendingCount }} 个班次待指派</span>
          </div>
        </el-card>

        <el-card class="card">
          <template #header>时间线</template>
          <div v-if="!detail.events.length" class="empty">暂无记录</div>
          <div v-for="e in detail.events" :key="e.id" class="event">
            <div class="event-title">
              {{ EVENT_TEXT[e.type] ?? e.type }}
              <span v-if="e.actor_name" class="event-actor">{{ e.actor_name }}</span>
            </div>
            <div v-if="e.note" class="event-note">{{ e.note }}</div>
            <div class="event-time">{{ fmtTime(e.created_at) }}</div>
          </div>
        </el-card>
      </div>
    </div>

    <el-dialog v-model="rejectVisible" title="驳回请假" width="420px">
      <el-input v-model="rejectReason" type="textarea" :rows="3" maxlength="200" show-word-limit
                placeholder="请填写驳回原因（必填）" />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="busy" @click="submitReject">确认驳回</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page { padding: 16px; }
.topbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.title { font-size: 16px; font-weight: 700; }
.progress { color: #606266; font-size: 13px; }
.notice { margin-bottom: 12px; }
.steps { background: #fff; border: 1px solid #ebeef5; border-radius: 8px; padding: 14px 8px; margin-bottom: 12px; }
.grid { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 12px; align-items: start; }
.side { display: flex; flex-direction: column; gap: 12px; }
.card { width: 100%; }
.shift-row { display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-bottom: 1px dashed #ebeef5; flex-wrap: wrap; }
.shift-title { font-weight: 600; font-size: 14px; }
.shift-time { color: #909399; font-size: 12px; margin-top: 2px; }
.shift-status { display: flex; align-items: center; gap: 8px; margin-top: 6px; font-size: 12px; }
.assignee { color: #606266; }
.forced { color: #e6a23c; }
.shift-ops { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.bulk { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 14px;
  padding-top: 12px; border-top: 1px solid #f2f6fc; }
.bulk-label { font-size: 12px; color: #606266; }
.info-row { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0; font-size: 13px; }
.info-row span { color: #909399; flex: none; }
.info-row b { font-weight: 500; text-align: right; word-break: break-word; }
.reject-note { margin-top: 10px; }
.actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 14px;
  padding-top: 12px; border-top: 1px solid #f2f6fc; }
.hint { color: #909399; font-size: 12px; }
.event { padding: 8px 0; border-bottom: 1px dashed #f0f0f0; }
.event-title { font-size: 13px; font-weight: 600; }
.event-actor { color: #409eff; font-weight: 400; margin-left: 6px; font-size: 12px; }
.event-note { font-size: 12px; color: #606266; margin-top: 2px; }
.event-time { font-size: 11px; color: #c0c4cc; margin-top: 2px; }
.empty { color: #909399; font-size: 13px; padding: 8px 0; }

@media (max-width: 1024px) {
  .grid { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .page { padding: 10px 10px 72px; }
  .shift-ops { width: 100%; }
  .shift-ops :deep(.el-select) { width: 100% !important; }
  .actions {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    margin: 0;
    padding: 10px 12px;
    background: #fff;
    border-top: 1px solid #ebeef5;
    z-index: 20;
  }
}
</style>
```

- [ ] **Step 2: 类型检查**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

- [ ] **Step 3: 提交**

```bash
git add web/src/views/LeaveDetailView.vue
git commit -m "feat(web): 请假详情页与主任工作台操作"
```

---

## Task 13: 审批台重做

**Files:**
- Modify: `web/src/views/ApprovalView.vue`（整文件替换）

- [ ] **Step 1: 用新实现替换**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)
const tab = ref('pending')

type ChipKey = 'pending' | 'awaiting' | 'done'

const chips: { key: ChipKey; label: string }[] = [
  { key: 'pending', label: '待审批' },
  { key: 'awaiting', label: '待顶班' },
  { key: 'done', label: '已处理' },
]

const counts = computed<Record<ChipKey, number>>(() => ({
  pending: rows.value.filter((r) => r.status === 'pending').length,
  awaiting: rows.value.filter((r) => ['awaiting_coverage', 'withdraw_pending'].includes(r.status)).length,
  done: rows.value.filter((r) => ['approved', 'rejected', 'withdrawn', 'voided'].includes(r.status)).length,
}))

const filtered = computed(() => {
  if (tab.value === 'pending') return rows.value.filter((r) => r.status === 'pending')
  if (tab.value === 'awaiting') {
    return rows.value.filter((r) => ['awaiting_coverage', 'withdraw_pending'].includes(r.status))
  }
  return rows.value.filter((r) => ['approved', 'rejected', 'withdrawn', 'voided'].includes(r.status))
})

const emptyText = computed(() =>
  tab.value === 'pending' ? '暂无待审批请假' : tab.value === 'awaiting' ? '暂无待顶班请假' : '暂无已处理请假',
)

function fmt(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

function open(row: LeaveOut): void {
  router.push({ name: 'leave-detail', params: { id: row.id } })
}

async function quickReject(row: LeaveOut): Promise<void> {
  const { value } = await ElMessageBox.prompt('请输入驳回原因（必填）', '驳回请假', {
    inputType: 'textarea',
    inputValidator: (v: string) => (v && v.trim() ? true : '请填写驳回原因'),
  })
  await api.rejectLeave(row.id, value.trim())
  ElMessage.success('已驳回')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title"><h3>审批与顶班</h3></div>

    <div class="chips">
      <button v-for="c in chips" :key="c.key" class="chip" :class="{ active: tab === c.key }"
              @click="tab = c.key">
        {{ c.label }}<b>{{ counts[c.key as keyof typeof counts] }}</b>
      </button>
    </div>

    <el-table :data="filtered" class="desktop" @row-click="open">
      <el-table-column prop="id" label="单号" width="70" />
      <el-table-column prop="person_name" label="申请人" width="100" />
      <el-table-column label="日期范围" width="200">
        <template #default="{ row }">{{ row.date_from }} ~ {{ row.date_to }}</template>
      </el-table-column>
      <el-table-column label="班次进度" width="110">
        <template #default="{ row }">{{ row.covered_shifts }}/{{ row.total_shifts }}</template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="提交时间" width="150">
        <template #default="{ row }">{{ fmt(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" text type="danger" @click.stop="quickReject(row)">
            驳回
          </el-button>
          <el-button text type="primary" @click.stop="open(row)">查看详情</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="mobile">
      <el-card v-for="row in filtered" :key="row.id" class="leave-card" @click="open(row)">
        <div class="card-head">
          <b>{{ row.person_name }}</b>
          <el-tag size="small" :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </div>
        <div class="card-line">{{ row.date_from }} ~ {{ row.date_to }}</div>
        <div class="card-line">班次进度 {{ row.covered_shifts }}/{{ row.total_shifts }}</div>
        <div class="card-line muted">提交 {{ fmt(row.created_at) }}</div>
        <div v-if="row.status === 'pending'" class="card-ops">
          <el-button size="small" type="danger" @click.stop="quickReject(row)">驳回</el-button>
        </div>
      </el-card>
    </div>

    <el-empty v-if="!filtered.length" :description="emptyText" />
  </div>
</template>

<style scoped>
.chips { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.chip { border: 1px solid #dcdfe6; background: #fff; border-radius: 16px; padding: 4px 14px;
  font-size: 13px; color: #606266; cursor: pointer; }
.chip b { margin-left: 6px; color: #909399; }
.chip.active { border-color: #409eff; color: #409eff; background: #ecf5ff; }
.chip.active b { color: #409eff; }
.desktop :deep(.el-table__row) { cursor: pointer; }
.mobile { display: none; }
.leave-card { margin-bottom: 10px; cursor: pointer; }
.card-head { display: flex; align-items: center; justify-content: space-between; }
.card-line { font-size: 13px; color: #606266; margin-top: 4px; }
.card-line.muted { color: #909399; font-size: 12px; }
.card-ops { margin-top: 8px; }
@media (max-width: 768px) {
  .desktop { display: none; }
  .mobile { display: block; }
}
</style>
```

- [ ] **Step 2: 类型检查**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

- [ ] **Step 3: 提交**

```bash
git add web/src/views/ApprovalView.vue
git commit -m "feat(web): 审批台改为筛选工作台并进入详情操作"
```

---

## Task 14: 我的请假列表

**Files:**
- Modify: `web/src/views/LeavesView.vue`（整文件替换）

- [ ] **Step 1: 用新实现替换**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)

function fmt(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

function goApply(): void {
  router.push({ name: 'leave-apply', query: { month: dayjs().format('YYYY-MM') } })
}

function open(row: LeaveOut): void {
  router.push({ name: 'leave-detail', params: { id: row.id } })
}

async function withdraw(row: LeaveOut): Promise<void> {
  if (row.status === 'pending') {
    await ElMessageBox.confirm('确认撤回该请假？', '撤回请假')
    await api.withdrawLeave(row.id)
    ElMessage.success('已撤回')
  } else {
    await ElMessageBox.confirm('撤回需主任同意，确认提交撤回申请？', '申请撤回')
    await api.withdrawLeave(row.id)
    ElMessage.success('撤回申请已提交')
  }
  await load()
}

async function cancelWithdraw(row: LeaveOut): Promise<void> {
  await api.cancelWithdrawLeave(row.id)
  ElMessage.success('已撤销撤回申请')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <h3>我的请假</h3>
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="goApply">发起请假</el-button>
    </div>
    <el-alert v-if="auth.isDirector" type="info" :closable="false" show-icon
              title="主任可见本机房全部请假，审批请前往审批台" class="notice" />
    <el-table :data="rows" @row-click="open">
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column label="起止" width="200">
        <template #default="{ row }">{{ row.date_from }} ~ {{ row.date_to }}</template>
      </el-table-column>
      <el-table-column label="班次进度" width="120">
        <template #default="{ row }">已顶班 {{ row.covered_shifts }}/{{ row.total_shifts }}</template>
      </el-table-column>
      <el-table-column label="状态" width="130">
        <template #default="{ row }">
          <el-tag :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="提交时间" width="160">
        <template #default="{ row }">{{ fmt(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150">
        <template #default="{ row }">
          <el-button v-if="['pending', 'awaiting_coverage', 'approved'].includes(row.status)
                           && row.person_id === auth.user?.id"
                     text type="primary" @click.stop="withdraw(row)">
            {{ row.status === 'pending' ? '撤回' : '申请撤回' }}
          </el-button>
          <el-button v-else-if="row.status === 'withdraw_pending' && row.person_id === auth.user?.id"
                     text type="warning" @click.stop="cancelWithdraw(row)">撤销撤回申请</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.notice { margin-bottom: 12px; }
.page :deep(.el-table__row) { cursor: pointer; }
</style>
```

- [ ] **Step 2: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/views/LeavesView.vue
git commit -m "feat(web): 我的请假展示顶班进度与撤回分支"
```

---

## Task 15: 提交请假后跳详情

**Files:**
- Modify: `web/src/views/LeaveApplyView.vue:191-205`

- [ ] **Step 1: 修改提交逻辑**

把 `submit` 改为：

```ts
async function submit() {
  if (!selected.value.length || submitting.value) return
  submitting.value = true
  try {
    const created = await api.createLeave({
      leave_type: leaveType.value,
      reason: remark.value.trim() || leaveType.value,
      shift_ids: selected.value.map((p) => p.duty_shift_id),
    })
    ElMessage.success('请假已提交')
    router.push({ name: 'leave-detail', params: { id: created.id }, query: { submitted: '1' } })
  } finally {
    submitting.value = false
  }
}
```

- [ ] **Step 2: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/views/LeaveApplyView.vue
git commit -m "feat(web): 请假提交后进入详情页回执"
```

---

## Task 16: 变更中心顶班卡文案

**Files:**
- Modify: `web/src/views/ChangesView.vue`

- [ ] **Step 1: 顶班卡改用扩展字段**

把模板中的：

```html
          <div v-for="c in pendingCovs" :key="c.id" class="row">
            <span>{{ shiftLabel(c.duty_shift_id) }} · 顶班</span>
```

替换为：

```html
          <div v-for="c in pendingCovs" :key="c.id" class="row">
            <span>
              {{ c.duty_date }} {{ c.shift_name }} {{ c.start_time }}-{{ c.end_time }}
              · 替 {{ c.leave_person_name }}（{{ c.leave_type }}）
            </span>
```

- [ ] **Step 2: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/views/ChangesView.vue
git commit -m "feat(web): 顶班卡展示日期班次与被顶班人"
```

---

## Task 17: 首页待办按角色显示

**Files:**
- Modify: `web/src/views/DashboardView.vue`

- [ ] **Step 1: 引入角色并限制两块待办**

script 顶部加：

```ts
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
```

模板中给两块加主任判断：

```html
          <div v-if="auth.isDirector && data?.pending.leaves !== undefined" class="todo" @click="router.push('/approval')">
            <span>待审批请假</span><b>{{ data.pending.leaves }}</b>
          </div>
          <div v-if="auth.isDirector && data?.pending.leave_pending !== undefined" class="todo" @click="router.push('/approval')">
            <span>待顶班班次</span><b>{{ data.pending.leave_pending }}</b>
          </div>
```

- [ ] **Step 2: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/views/DashboardView.vue
git commit -m "feat(web): 首页待审批待顶班仅主任可见"
```

---

## Task 18: 消息跳转与未读角标

**Files:**
- Modify: `web/src/views/MessagesView.vue`
- Modify: `web/src/layouts/AppLayout.vue`

- [ ] **Step 1: 消息跳转直达单据**

把 `jump` 替换为：

```ts
function jump(row: MessageOut): void {
  if (row.ref_type === 'leave' && row.ref_id) {
    router.push(`/leaves/${row.ref_id}`)
  } else if (['swap', 'substitute', 'coverage'].includes(row.ref_type ?? '')) {
    router.push('/changes')
  }
}
```

- [ ] **Step 2: 布局未读角标**

`AppLayout.vue` script 改为（保留原有菜单与登出逻辑，只加未读部分）：

```ts
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const isMobile = ref(window.innerWidth < 768)
const collapsed = ref(isMobile.value)
const unread = ref(0)

function onResize(): void { isMobile.value = window.innerWidth < 768 }
function onMenuSelect(): void { if (isMobile.value) collapsed.value = true }

async function loadUnread(): Promise<void> {
  try {
    unread.value = (await api.unreadCount()).count
  } catch {
    unread.value = 0
  }
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  loadUnread()
})
onBeforeUnmount(() => window.removeEventListener('resize', onResize))
watch(() => route.fullPath, loadUnread)
```

模板两处：

侧边栏菜单项：

```html
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <span class="menu-label">{{ item.label }}</span>
          <el-badge v-if="item.path === '/messages' && unread" :value="unread" class="menu-badge" />
        </el-menu-item>
```

顶栏右侧：

```html
          <el-badge :value="unread" :hidden="!unread">
            <el-button text @click="router.push('/messages')">🔔 消息</el-button>
          </el-badge>
```

样式追加：

```css
.menu-label { flex: 1; }
.menu-badge { display: inline-flex; }
```

- [ ] **Step 3: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/views/MessagesView.vue web/src/layouts/AppLayout.vue
git commit -m "feat(web): 消息直达请假详情与未读角标"
```

---

## Task 19: 日历角标、气泡锁班与换班页

**Files:**
- Modify: `web/src/utils/roster.ts`
- Modify: `web/src/components/RosterCell.vue`
- Modify: `web/src/components/RosterDayList.vue`
- Modify: `web/src/components/ShiftPopover.vue`
- Modify: `web/src/views/SwapApplyView.vue`

- [ ] **Step 1: 角标优先级加待审批请假**

`utils/roster.ts`：

```ts
export function groupHasPendingLeave(group: RosterItem[]): boolean {
  return group.some((p) => p.leave_status === 'pending')
}

/** 状态角标：冲突 > 待审批假 > 请假 > 换班 > 顶班 > 代班 */
export function cornerMark(group: RosterItem[]): string {
  if (group.some((p) => p.status === 'conflict')) return '⚠'
  if (groupHasPendingLeave(group)) return '假'
  if (group.some((p) => p.status === 'leave_pending')) return '假'
  if (group.some((p) => p.mark === 'swap')) return '↔'
  if (group.some((p) => p.mark === 'cover')) return '↑'
  if (group.some((p) => p.mark === 'substitute')) return '→'
  return ''
}
```

- [ ] **Step 2: 日历格显示浅灰虚线**

`RosterCell.vue` import 增加 `groupHasPendingLeave`，并改 `chipTitle` 与 class：

```ts
function chipTitle(group: RosterItem[]): string {
  const time = `${group[0].shift_name} ${hm(group[0].start_time)}-${group[0].end_time <= group[0].start_time ? '次日' : ''}${hm(group[0].end_time)}`
  return groupHasPendingLeave(group) ? `${time} · 请假待审批` : time
}
```

模板 chip 的 `:class` 增加：

```html
           'leave-pending': groupHasPendingLeave(group),
```

样式追加：

```css
.chip.leave-pending {
  outline: 1px dashed #c0c4cc;
}

.chip.leave-pending .corner {
  color: #909399;
}
```

- [ ] **Step 3: 日列表角标置灰**

`RosterDayList.vue` import 增加 `groupHasPendingLeave`，改：

```html
            <span v-if="cornerMark(group)" class="b-mark"
                  :class="{ pending: groupHasPendingLeave(group) }">{{ cornerMark(group) }}</span>
```

样式追加：

```css
.b-mark.pending { color: #909399; }
```

- [ ] **Step 4: 气泡显示状态并禁用动作**

`ShiftPopover.vue` script 改为（只改相关部分）：

```ts
const leaveBlocked = computed(() => props.items.some((i) => !!i.leave_status))

function actionKind(item: RosterItem): string {
  if (item.leave_status === 'pending') return '请假待审批'
  if (item.leave_status) return '请假中'
  if (item.status === 'leave_pending') return '请假中'
  if (item.mark !== 'none') return markLabel[item.mark]
  return ''
}

const actions = computed(() => {
  const list: { kind: ShiftAction['kind']; label: string; icon: string }[] = []
  if (hasMyActiveSlot.value) {
    list.push({ kind: 'swap', label: '发起换班', icon: '🔄' })
    list.push({ kind: 'substitute', label: '找人代班', icon: '↗' })
  }
  if (props.canRequestLeave && hasMyActiveSlot.value && !leaveBlocked.value) {
    list.push({ kind: 'leave', label: '请假', icon: '💼' })
  }
  return list
})
```

状态标签 class 增加待审批样式：

```html
        <span v-if="actionKind(p)" class="status-tag"
              :class="{ leave: p.status === 'leave_pending' || p.leave_status, pending: p.leave_status === 'pending' }">
          {{ actionKind(p) }}
        </span>
```

动作按钮：

```html
      <button v-for="a in actions" :key="a.kind" class="action-btn" :disabled="leaveBlocked"
              :title="leaveBlocked ? '该班次有请假待审批/处理中，暂不可变更' : ''"
              @click="onAction(a.kind)">
```

样式追加：

```css
.status-tag.pending {
  background: #f4f4f5;
  color: #909399;
}

.action-btn:disabled {
  color: #c0c4cc;
  cursor: not-allowed;
  background: transparent;
}
```

- [ ] **Step 5: 换班页不可选待审批请假班次**

`SwapApplyView.vue`：

```ts
function isAvailable(item: RosterItem): boolean {
  if (item.leave_status) return false
  if (item.status !== 'scheduled') return false
  if (item.leave_request_id || item.coverage_id) return false
  if (item.mark !== 'none') return false
  let end = dayjs(`${item.duty_date} ${item.end_time}`)
  if (item.end_time <= item.start_time) end = end.add(1, 'day')
  return dayjs().isBefore(end)
}
```

```ts
function disableReason(item: RosterItem): string {
  if (item.leave_status === 'pending') return '该班次有请假待审批'
  if (item.leave_status) return '该班次已有请假'
  if (item.status === 'leave_pending') return '该班次已有请假'
  ...
}
```

- [ ] **Step 6: 类型检查并提交**

Run: `cd web && npx vue-tsc --noEmit`
Expected: PASS

```bash
git add web/src/utils/roster.ts web/src/components/RosterCell.vue web/src/components/RosterDayList.vue web/src/components/ShiftPopover.vue web/src/views/SwapApplyView.vue
git commit -m "feat(web): 待审批请假锁班角标与入口置灰"
```

---

## Task 20: 构建、部署与线上验收

- [ ] **Step 1: 本地全量校验**

Run: `cd backend && pytest tests/test_leave.py tests/test_coverage.py -q`
Expected: 全 PASS

Run: `cd backend && pytest -q`
Expected: 不劣于基线（8 failed / 54 passed + 新增 passed）

Run: `cd web && npm run build`
Expected: 构建成功，无 TS 错误

- [ ] **Step 2: 提交并 push**

```bash
git add docs/superpowers/plans/2026-12-13-leave-flow.md
git commit -m "docs(plan): 请假全流程实现计划"
git push origin master
```

- [ ] **Step 3: 部署前端**

```bash
ssh -p 11022 root@47.109.201.253 'rm -rf /tmp/dist'
scp -P 11022 -r web/dist root@47.109.201.253:/tmp
ssh -p 11022 root@47.109.201.253 "docker run --rm -v deploy_webdist:/out -v /tmp/dist:/src:ro alpine sh -c 'rm -rf /out/* && cp -r /src/. /out/ && chmod -R a+rX /out'"
```

- [ ] **Step 4: 部署后端（自动迁移）**

```bash
ssh -p 11022 root@47.109.201.253 'cd /opt/duty-scheduler && git pull --ff-only && cd deploy && docker compose up -d --build backend'
ssh -p 11022 root@47.109.201.253 'cd /opt/duty-scheduler/deploy && docker compose logs --tail=80 backend'
```

Expected: 日志出现 `Running upgrade b1a5e11e0002 -> b1a5e11e0003`。

- [ ] **Step 5: 生成 QA 账号与 QA 班次**

用服务端脚本生成（随机密码，不经 shell 明文传输），脚本用 `app.core.security.hash_password`、`app.db.session.SessionLocal`、`app.models.entities`，`scp` 到 `/tmp` 后：

```bash
ssh -p 11022 root@47.109.201.253 'cd /opt/duty-scheduler/deploy && docker compose cp /tmp/qa_seed_leave.py backend:/app/ && docker compose exec -T backend python /app/qa_seed_leave.py'
```

要求脚本输出：QA 值机员 / 主任 / 检修人员用户名与随机密码、QA 班次 id（未来 3 天，每班一个人）。

- [ ] **Step 6: 线上走查（桌面 1280 + 移动 390）**

用 Playwright 脚本（`C:\Users\11030\AppData\Local\Temp\pwtest`，chromium）逐条验证并截图：

1. 值机员提交请假 → 详情页提示「已提交，等待主任审批」→ 日历出现浅灰虚线「假」。
2. 主任登录 → 侧边栏/铃铛有未读 badge → 审批台「待审批」+1。
3. 气泡、换班页、代班入口对该班次不可操作且提示原因。
4. 主任驳回必填原因 → 申请人收到含原因消息 → 详情展示原因，日历角标消失。
5. 主任指派顶班 → 顶班人收到消息 → 变更中心显示「日期 班次 时间 · 替 某某（类型）」。
6. 顶班人拒绝 → 主任消息直达详情 → 行内「被拒绝」可改派，且不新增顶班行。
7. 全部确认 → 请假「已生效」→ 申请人收到「请假已通过」→ 日历「顶班中」。
8. 申请人「申请撤回」→「撤回待审批」→ 主任同意 →「已撤回」、班次回退、无「顶班中」残留；再走一遍拒绝分支恢复「已生效」。
9. 主任作废 → 申请人收到消息 → 未开始班次回退且 `mark` 清空。
10. 对已开始班次指派/确认/强制/撤销均返回中文 409。
11. 详情时间线完整显示提交、驳回/指派、确认/拒绝、撤回、作废及操作人。
12. 390px 下审批台为卡片列表、详情页单列且操作吸底，无横向滚动。
13. 值机员首页不出现「待审批请假 / 待顶班班次」入口。

截图存到 `docs/superpowers/qa/2026-12-13-leave-flow/`（桌面/移动分目录）。

- [ ] **Step 7: 清理 QA 数据**

运行清理脚本删除 QA 账号、请假单、顶班、事件与班次，并确认线上原有数据未受影响。

- [ ] **Step 8: 记录验收结果**

把 13 条验收结果与截图路径写入 `docs/superpowers/qa/2026-12-13-leave-flow/report.md`，提交：

```bash
git add docs/superpowers/qa/2026-12-13-leave-flow
git commit -m "docs(qa): 请假全流程线上验收记录"
git push origin master
```

---

## 自检清单

- [ ] 规格 4.1 状态机每个转移都有对应接口/服务实现（Task 3/4/5/6）。
- [ ] 规格 4.3 锁班：`leave_options`、`swap.create`、`substitute.create` 后端校验已存在；前端角标/置灰在 Task 19。
- [ ] 规格 4.4 时间规则：指派/确认/强制/撤销均用 `shift_started`；撤回/作废只回退未开始班次。
- [ ] 规格 5 数据模型与迁移字段名一致：`reject_reason`、`leave_events`、`withdraw_pending`。
- [ ] 规格 6 接口：列表 `status`、详情、驳回、撤回四接口、作废、批量指派复用行、候选 coverage、CoverageOut 扩展、roster 字段、unread-count 全部覆盖。
- [ ] 规格 8 通知清单 12 条全部有 `ref_type` 与中文正文。
- [ ] 规格 7 前端页面：详情、审批台、我的请假、提交跳转、变更中心、首页、消息、角标、气泡、换班页全部覆盖。
- [ ] 规格 12 验收 13 条与 Task 20 Step 6 一一对应。
- [ ] 未使用 `git add -A` / `git add .` / `git reset` / `git checkout --`。





