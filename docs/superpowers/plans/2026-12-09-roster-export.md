# 值班表导出 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在排班日历提供「导出值班表」，按附件版式生成当月 xlsx。

**Architecture:** FastAPI 新增 `GET /roster/export`，`app/services/roster_export.py` 用 openpyxl 按 `DutyShift` 数据组装工作簿；前端复用 axios 以 blob 下载。

**Tech Stack:** FastAPI · SQLAlchemy async · openpyxl · Vue 3 + Element Plus + axios

**Spec:** `docs/superpowers/specs/2026-12-09-roster-export-design.md`

---

### Task 1: 后端导出服务与测试

**Files:**
- Create: `backend/app/services/roster_export.py`
- Create: `backend/tests/test_roster_export.py`
- Modify: `backend/pyproject.toml:5-17`

- [ ] **Step 1: 增加依赖**

```toml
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
  "pypinyin>=0.51",
  "openpyxl>=3.1",
]
```

Run: `python -m pip install "openpyxl>=3.1"`（本地已有可跳过）

- [ ] **Step 2: 写失败测试**

创建 `backend/tests/test_roster_export.py`：

```python
from datetime import date, time
from io import BytesIO
from uuid import uuid4

from openpyxl import load_workbook

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台-{uuid4().hex[:8]}")
    session.add(st)
    await session.flush()
    room = Room(station_id=st.id, name="中波机房")
    session.add(room)
    await session.flush()
    director = Person(room_id=room.id, name="张建国", role=Role.director)
    maintainer = Person(room_id=room.id, name="陈静", role=Role.maintenance)
    op_a = Person(room_id=room.id, name="李强", role=Role.operator)
    op_b = Person(room_id=room.id, name="王芳", role=Role.operator)
    session.add_all([director, maintainer, op_a, op_b])
    await session.flush()
    early = ShiftDefinition(room_id=room.id, name="早班", start_time=time(0, 0), end_time=time(8, 0))
    mid = ShiftDefinition(room_id=room.id, name="中班", start_time=time(8, 0), end_time=time(16, 0))
    late = ShiftDefinition(room_id=room.id, name="晚班", start_time=time(16, 0), end_time=time(0, 0))
    session.add_all([early, mid, late])
    await session.flush()
    # 11月2日（周一）：原排班人李强，实际换给王芳
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=early.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                          original_person_id=op_a.id, actual_person_id=op_b.id))
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=mid.id, slot_index=0,
                          shift_name="中班", start_time=time(8, 0), end_time=time(16, 0),
                          original_person_id=op_b.id, actual_person_id=op_b.id))
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=late.id, slot_index=0,
                          shift_name="晚班", start_time=time(16, 0), end_time=time(0, 0),
                          original_person_id=op_b.id, actual_person_id=op_b.id))
    # 11月7日（周六）
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 7), shift_def_id=early.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                          original_person_id=op_a.id, actual_person_id=op_a.id))
    await session.commit()
    return room, op_a


async def test_export_month_xlsx(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2026-11"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "2026%E5%B9%B411%E6%9C%88" in resp.headers["content-disposition"]

    ws = load_workbook(BytesIO(resp.content)).active
    assert ws.title == "11月"
    assert ws["A1"].value == "2026年11月中波机房值班表"
    assert "A1:G1" in {str(r) for r in ws.merged_cells.ranges}
    assert ws["A2"].value == "日期"
    assert ws["B2"].value == "星期"
    assert ws["C2"].value == "早班\n00:00--08:00"
    assert ws["D2"].value == "中班\n08:00--16:00"
    assert ws["E2"].value == "晚班\n16:00--24:00"
    assert ws["F2"].value == "检修班"
    assert ws["G2"].value == "备注"
    assert ws.max_row == 32  # 标题 + 表头 + 30 天

    # 11月1日 周日
    assert ws.cell(3, 1).value == 1
    assert ws.cell(3, 2).value == "日"
    assert ws.cell(3, 3).value is None
    assert ws.cell(3, 6).value is None

    # 11月2日 周一：导出原排班人，而非实际值班人
    assert ws.cell(4, 1).value == 2
    assert ws.cell(4, 2).value == "一"
    assert ws.cell(4, 3).value == "李强"
    assert ws.cell(4, 6).value == "张建国 陈静"
    assert ws.cell(4, 7).value is None

    # 11月7日 周六：检修班留空
    assert ws.cell(9, 2).value == "六"
    assert ws.cell(9, 6).value is None


async def test_export_invalid_month(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2026/11"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "bad_month"


async def test_export_empty_month_falls_back_to_shift_defs(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2025-01"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.content)).active
    assert ws["C2"].value == "早班\n00:00--08:00"
    assert ws["D2"].value == "中班\n08:00--16:00"
    assert ws["E2"].value == "晚班\n16:00--24:00"
    assert ws.max_row == 33  # 2025-01 共 31 天
```

- [ ] **Step 3: 运行测试确认失败**

Run（无本地 Postgres 时用 sqlite）：

```powershell
cd backend
$env:DATABASE_URL='sqlite+aiosqlite:///./_test.db'
$env:TEST_DATABASE_URL='sqlite+aiosqlite:///./_test.db'
python -m pytest tests/test_roster_export.py -q
```

Expected: FAIL（`/api/v1/roster/export` 返回 404 或导入 `roster_export` 失败）。

- [ ] **Step 4: 实现导出服务**

创建 `backend/app/services/roster_export.py`：

```python
import calendar
from datetime import date, time, timedelta
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.models import DutyShift, Person, Room, ShiftDefinition
from app.models.enums import PersonStatus, Role, ShiftDefStatus

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_WEEKDAY_CN = ["一", "二", "三", "四", "五", "六", "日"]
_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center")
_WRAP_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _hhmm(t: time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def _end_hhmm(t: time) -> str:
    return "24:00" if t.hour == 0 and t.minute == 0 else _hhmm(t)


async def build_roster_workbook(
    db: AsyncSession, room_id: int, month_start: date
) -> tuple[bytes, str]:
    last_day = date(
        month_start.year,
        month_start.month,
        calendar.monthrange(month_start.year, month_start.month)[1],
    )

    room = await db.get(Room, room_id)
    if room is None:
        raise not_found("机房不存在")

    rows = (await db.execute(
        select(DutyShift).where(
            DutyShift.room_id == room_id,
            DutyShift.duty_date.between(month_start, last_day),
        ).order_by(DutyShift.duty_date, DutyShift.shift_def_id, DutyShift.slot_index)
    )).scalars().all()

    name_ids = {r.original_person_id or r.actual_person_id for r in rows}
    name_ids.discard(None)
    name_by_id: dict[int, str] = {}
    if name_ids:
        people = (await db.execute(select(Person).where(Person.id.in_(name_ids)))).scalars().all()
        name_by_id = {p.id: p.name for p in people}

    shift_cols: dict[int, tuple[str, time, time]] = {}
    for r in rows:
        shift_cols.setdefault(r.shift_def_id, (r.shift_name, r.start_time, r.end_time))
    if not shift_cols:
        defs = (await db.execute(
            select(ShiftDefinition).where(
                ShiftDefinition.room_id == room_id,
                ShiftDefinition.status == ShiftDefStatus.active,
            )
        )).scalars().all()
        for d in defs:
            shift_cols[d.id] = (d.name, d.start_time, d.end_time)
    ordered_shifts = sorted(shift_cols.items(), key=lambda kv: (kv[1][1], kv[0]))

    staff = (await db.execute(
        select(Person).where(
            Person.room_id == room_id,
            Person.status == PersonStatus.active,
            Person.role.in_([Role.director, Role.maintenance]),
        )
    )).scalars().all()
    inspection_names = [
        p.name for p in sorted(staff, key=lambda p: (0 if p.role == Role.director else 1, p.id))
    ]
    inspection_text = " ".join(inspection_names) or None

    names_by_cell: dict[tuple[date, int], list[str]] = {}
    for r in rows:
        pid = r.original_person_id or r.actual_person_id
        name = name_by_id.get(pid) if pid is not None else None
        if name:
            names_by_cell.setdefault((r.duty_date, r.shift_def_id), []).append(name)

    wb = Workbook()
    ws = wb.active
    ws.title = f"{month_start.month}月"

    ncols = 4 + len(ordered_shifts)
    title = f"{month_start.year}年{month_start.month}月{room.name}值班表"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.cell(1, 1, title)
    ws.cell(1, 1).font = Font(name="黑体", size=14, bold=True)
    ws.cell(1, 1).alignment = _CENTER
    for c in range(1, ncols + 1):
        ws.cell(1, c).border = Border(bottom=_THIN)

    headers = ["日期", "星期"]
    headers += [f"{name}\n{_hhmm(st)}--{_end_hhmm(et)}" for _, (name, st, et) in ordered_shifts]
    headers += ["检修班", "备注"]
    ws.row_dimensions[2].height = 30
    for c, text in enumerate(headers, start=1):
        cell = ws.cell(2, c, text)
        cell.font = Font(name="等线", size=12, bold=True)
        cell.alignment = _WRAP_CENTER if 3 <= c <= 2 + len(ordered_shifts) else _CENTER
        cell.border = _BORDER

    row_idx = 3
    day = month_start
    while day <= last_day:
        values: list[object] = [day.day, _WEEKDAY_CN[day.weekday()]]
        for shift_def_id, _ in ordered_shifts:
            values.append(" ".join(names_by_cell.get((day, shift_def_id), [])) or None)
        values.append(inspection_text if day.weekday() < 5 else None)
        values.append(None)
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row_idx, c, value)
            if c == ncols - 1:
                cell.font = Font(name="等线", size=10)
            elif c == ncols:
                cell.font = Font(name="等线", size=11)
            else:
                cell.font = Font(name="等线", size=12)
            cell.alignment = _CENTER
            cell.border = _BORDER
        row_idx += 1
        day += timedelta(days=1)

    widths = {1: 5.6, 2: 6.0}
    for i in range(len(ordered_shifts)):
        widths[3 + i] = 14.0
    widths[ncols - 1] = 22.0
    widths[ncols] = 12.5
    for c, width in widths.items():
        ws.column_dimensions[get_column_letter(c)].width = width

    buf = BytesIO()
    wb.save(buf)
    filename = f"{month_start.year}年{month_start.month}月{room.name}值班表.xlsx"
    return buf.getvalue(), filename
```

- [ ] **Step 5: 注册导出接口**

修改 `backend/app/api/v1/roster.py`：

```python
from datetime import date, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response

from app.services.roster_export import XLSX_MEDIA_TYPE, build_roster_workbook


@router.get("/export")
async def export_roster(
    month: str = Query(),
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    try:
        month_start = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise AppError("bad_month", "月份格式应为 YYYY-MM", 400)
    rid = resolve_room(actor, room_id)
    if rid is None:
        raise AppError("room_required", "需指定机房", 400)
    content, filename = await build_roster_workbook(db, rid, month_start)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"roster.xlsx\"; "
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )
```

- [ ] **Step 6: 运行测试确认通过**

```powershell
cd backend
$env:DATABASE_URL='sqlite+aiosqlite:///./_test.db'
$env:TEST_DATABASE_URL='sqlite+aiosqlite:///./_test.db'
python -m pytest tests/test_roster_export.py -q
```

Expected: 3 passed。

- [ ] **Step 7: 提交后端**

```bash
git add backend/pyproject.toml backend/app/services/roster_export.py backend/app/api/v1/roster.py backend/tests/test_roster_export.py
git commit -m "feat(roster): export monthly duty roster as xlsx"
```

---

### Task 2: 前端导出 API 与按钮

**Files:**
- Modify: `web/src/api/endpoints.ts:17-24`
- Modify: `web/src/views/RosterView.vue`

- [ ] **Step 1: 增加 API**

在 `endpoints.ts` 的 `roster` 相关方法后加：

```ts
exportRoster: (month: string, roomId?: number) =>
  http.get<Blob>('/roster/export', {
    params: { month, room_id: roomId },
    responseType: 'blob',
  }),
```

- [ ] **Step 2: RosterView 下载逻辑**

在 `const loading = ref(false)` 下增加 `const exporting = ref(false)`，并新增：

```ts
function parseFilename(disposition: string | undefined): string {
  if (!disposition) return ''
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (star) return decodeURIComponent(star[1])
  const plain = /filename="?([^";]+)"?/i.exec(disposition)
  return plain ? plain[1] : ''
}

async function exportRoster() {
  exporting.value = true
  try {
    const resp = await api.exportRoster(month.value)
    const filename =
      parseFilename(resp.headers['content-disposition']) || `值班表-${month.value}.xlsx`
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  } catch {
    /* axios 拦截器统一提示 */
  } finally {
    exporting.value = false
  }
}
```

- [ ] **Step 3: 工具栏按钮**

在 `toolbar-right` 内最前面加：

```html
<el-button size="small" type="success" plain :loading="exporting" @click="exportRoster">
  ⬇ 导出值班表
</el-button>
```

- [ ] **Step 4: 构建**

Run: `cd web && npm run build`
Expected: 构建成功，无 TS 报错。

- [ ] **Step 5: 提交前端**

```bash
git add web/src/api/endpoints.ts web/src/views/RosterView.vue
git commit -m "feat(roster): add export button to roster toolbar"
```

---

### Task 3: 部署验证

- [ ] **Step 1: 重建 backend 并更新前端产物**

```bash
ssh -p 11022 root@47.109.201.253
cd /opt/duty-scheduler
git pull
cd deploy && docker compose build backend && docker compose up -d backend
cd .. && docker compose --profile build run --rm web-build
```

- [ ] **Step 2: 线上验证**

登录排班日历 → 选择月份 → 点「⬇ 导出值班表」→ 检查下载文件名、标题、班次原排班人、检修班仅工作日、备注为空。
