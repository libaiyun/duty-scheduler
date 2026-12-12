# 变更中心换班待确认展示明细：实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让换班确认方在变更中心直接看到「谁发起、你将接手哪几个班次、你将交出哪几个班次」，不再对着 `换班 #12（发起人 #5）` 盲点确认。

**Architecture:** 后端在 `SwapOut` 上挂两侧班次摘要，由一个批量函数固定三次 `IN` 查询填充，所有返回 `SwapOut` 的接口共用；前端只改一个卡片模板与对应样式。

**Tech Stack:** FastAPI + SQLAlchemy(async) + Pydantic v2 + pytest（PostgreSQL 16）；Vue 3 `<script setup lang="ts">` + Element Plus + Vite + vue-tsc。

**规格：** `docs/superpowers/specs/2026-12-12-swap-detail-in-changes-design.md`

---

## 前置检查

- [ ] **P1: 确认测试库可用**

Run:
```powershell
docker ps --filter "name=duty-test-db" --format "{{.Names}} {{.Status}}"
```
Expected: `duty-test-db Up ...`

若已停止：`docker start duty-test-db`。若不存在：`docker run -d --name duty-test-db -e POSTGRES_USER=duty -e POSTGRES_PASSWORD=duty -e POSTGRES_DB=duty_test -p 5433:5432 postgres:16`。

- [ ] **P2: 确认后端基线绿**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py -v
```
Expected: `3 passed`（`test_swap_confirm_effective`、`test_swap_rejects_duplicate_target`、`test_swap_equal_sets_ok`）。

---

## File Structure

| 文件 | 动作 | 职责 |
| --- | --- | --- |
| `backend/app/schemas/swap.py` | 修改 | 新增 `SwapShiftBrief`；`SwapOut` 补两个明细字段 |
| `backend/app/services/swap.py` | 修改 | 新增 `load_briefs` 批量装载函数 |
| `backend/app/api/v1/swap.py` | 修改 | 新增 `_serialize`；6 个接口改用它 |
| `backend/tests/test_swap.py` | 修改 | 新增列表明细用例 |
| `web/src/api/types.ts` | 修改 | 新增 `SwapShiftBrief`；`SwapOut` 补两个字段 |
| `web/src/views/ChangesView.vue` | 修改 | 待确认换班卡片改版 + 样式 |

---

### Task 1: 后端补明细字段

**Files:**
- Modify: `backend/app/schemas/swap.py`
- Modify: `backend/app/services/swap.py`
- Modify: `backend/app/api/v1/swap.py`
- Test: `backend/tests/test_swap.py`

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_swap.py` 文件末尾追加：

```python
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
```

- [ ] **Step 2: 跑测试确认失败**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py::test_swap_list_returns_shift_briefs -q
```
Expected: FAIL，报 `KeyError: 'initiator_shifts'`（`created.json()` 里还没有这个键）。

- [ ] **Step 3: 扩展 schema**

把 `backend/app/schemas/swap.py` 整文件替换为：

```python
from datetime import date, time

from pydantic import BaseModel


class SwapPairIn(BaseModel):
    initiator_shift_id: int
    target_shift_id: int


class SwapCreateIn(BaseModel):
    target_id: int
    pairs: list[SwapPairIn]


class SwapShiftBrief(BaseModel):
    id: int
    duty_date: date
    shift_name: str
    start_time: time
    end_time: time
    person_id: int | None = None
    person_name: str = ""


class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str
    initiator_shifts: list[SwapShiftBrief] = []
    target_shifts: list[SwapShiftBrief] = []

    model_config = {"from_attributes": True}
```

两个明细字段必须带 `= []` 默认值：`create` / `confirm` / `reject` / `cancel` / `director-reject` 返回的是裸 ORM 对象，没有这两个属性，无默认值会让 `from_attributes` 校验直接抛错。

- [ ] **Step 4: 新增批量装载函数**

在 `backend/app/services/swap.py` 顶部 import 区补两行（放在现有 import 之后）：

```python
from collections.abc import Sequence

from app.schemas.swap import SwapShiftBrief
```

在文件末尾追加：

```python
async def load_briefs(
    db: AsyncSession, swaps: Sequence[SwapRequest]
) -> dict[int, tuple[list[SwapShiftBrief], list[SwapShiftBrief]]]:
    """批量装载换班单两侧的班次摘要，固定三次 IN 查询，不随单据数量增长。"""
    if not swaps:
        return {}
    ids = [s.id for s in swaps]
    result: dict[int, tuple[list[SwapShiftBrief], list[SwapShiftBrief]]] = {i: ([], []) for i in ids}

    items = (
        await db.execute(select(SwapItem).where(SwapItem.swap_request_id.in_(ids)))
    ).scalars().all()
    if not items:
        return result

    shift_ids = {it.initiator_shift_id for it in items} | {it.target_shift_id for it in items}
    shifts = {
        ds.id: ds
        for ds in (await db.execute(select(DutyShift).where(DutyShift.id.in_(shift_ids)))).scalars().all()
    }

    person_ids = {ds.original_person_id for ds in shifts.values() if ds.original_person_id}
    names: dict[int, str] = {}
    if person_ids:
        names = {
            p.id: p.name
            for p in (await db.execute(select(Person).where(Person.id.in_(person_ids)))).scalars().all()
        }

    def _brief(ds: DutyShift) -> SwapShiftBrief:
        return SwapShiftBrief(
            id=ds.id,
            duty_date=ds.duty_date,
            shift_name=ds.shift_name,
            start_time=ds.start_time,
            end_time=ds.end_time,
            person_id=ds.original_person_id,
            person_name=names.get(ds.original_person_id, "") if ds.original_person_id else "",
        )

    for it in items:
        init, tgt = result[it.swap_request_id]
        a = shifts.get(it.initiator_shift_id)
        b = shifts.get(it.target_shift_id)
        if a:
            init.append(_brief(a))
        if b:
            tgt.append(_brief(b))

    for init, tgt in result.values():
        init.sort(key=lambda x: (x.duty_date, x.start_time or time.min))
        tgt.sort(key=lambda x: (x.duty_date, x.start_time or time.min))
    return result
```

`start_time` 在模型上可空，排序键用 `or time.min` 兜底，否则 `None` 与 `time` 比较会抛 `TypeError`。

- [ ] **Step 5: 接口统一填充**

在 `backend/app/api/v1/swap.py` 的 `_get` 之后追加：

```python
async def _serialize(db: AsyncSession, sws: list[SwapRequest]) -> list[SwapOut]:
    briefs = await svc.load_briefs(db, sws)
    out: list[SwapOut] = []
    for sw in sws:
        init, tgt = briefs.get(sw.id, ([], []))
        out.append(
            SwapOut.model_validate(sw).model_copy(
                update={"initiator_shifts": init, "target_shifts": tgt}
            )
        )
    return out
```

然后把 6 处返回值改掉：

`create`（第 22 行）`return sw` → `return (await _serialize(db, [sw]))[0]`

`list_swaps`（第 30 行）`return (await db.execute(stmt)).scalars().all()` →

```python
    rows = (await db.execute(stmt)).scalars().all()
    return await _serialize(db, list(rows))
```

`confirm`（第 45 行）、`reject`（第 53 行）、`director_reject`（第 61 行）、`cancel`（第 69 行）的 `return sw` 全部改为：

```python
    return (await _serialize(db, [sw]))[0]
```

- [ ] **Step 6: 跑测试确认通过**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py -v
```
Expected: `4 passed`。

- [ ] **Step 7: 确认没有引入回归**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```
Expected: `failed` 数量不高于改动前基线（基线为 8 个失败，全部集中在 `tests/test_persons.py` 与 `tests/test_shifts.py`，与换班无关）。若 `tests/test_swap.py` 出现失败，必须修到绿。

- [ ] **Step 8: 提交**

```powershell
git add backend/app/schemas/swap.py backend/app/services/swap.py backend/app/api/v1/swap.py backend/tests/test_swap.py
git commit -m "feat(swap): 换班单返回两侧班次明细"
```

---

### Task 2: 前端展示明细

**Files:**
- Modify: `web/src/api/types.ts`
- Modify: `web/src/views/ChangesView.vue`

- [ ] **Step 1: 补类型**

把 `web/src/api/types.ts` 第 163-168 行的：

```ts
export interface SwapOut {
  id: number
  initiator_id: number
  target_id: number
  status: string
}
```

替换为：

```ts
export interface SwapShiftBrief {
  id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  person_id: number | null
  person_name: string
}

export interface SwapOut {
  id: number
  initiator_id: number
  target_id: number
  status: string
  initiator_shifts: SwapShiftBrief[]
  target_shifts: SwapShiftBrief[]
}
```

- [ ] **Step 2: 补展示辅助函数**

把 `web/src/views/ChangesView.vue` 第 7 行的 import 改为：

```ts
import type { CoverageOut, RosterItem, SubstituteOut, SwapOut, SwapShiftBrief } from '@/api/types'
```

在 `shiftLabel` 函数之后（第 31 行后）追加：

```ts
function briefLabel(b: SwapShiftBrief): string {
  return `${dayjs(b.duty_date).format('MM-DD')} ${b.shift_name}`
}
function hasSwapDetail(s: SwapOut): boolean {
  return (s.initiator_shifts?.length ?? 0) > 0 || (s.target_shifts?.length ?? 0) > 0
}
function initiatorName(s: SwapOut): string {
  return s.initiator_shifts?.[0]?.person_name || `#${s.initiator_id}`
}
```

- [ ] **Step 3: 改待确认卡片模板**

把第 153-161 行的：

```html
        <el-card v-if="pendingSwaps.length" header="换班待确认">
          <div v-for="s in pendingSwaps" :key="s.id" class="row">
            <span>换班 #{{ s.id }}（发起人 #{{ s.initiator_id }}）</span>
            <div>
              <el-button size="small" type="primary" @click="confirmSwap(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSwap(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
```

替换为：

```html
        <el-card v-if="pendingSwaps.length" header="换班待确认">
          <div v-for="s in pendingSwaps" :key="s.id" class="row swap-row">
            <div v-if="hasSwapDetail(s)" class="swap-info">
              <div class="swap-title">{{ initiatorName(s) }} 申请与你互换班次</div>
              <div class="swap-line">
                <span class="k">你将接手</span>
                <span v-for="b in s.initiator_shifts" :key="'in-' + b.id" class="pill incoming">{{ briefLabel(b) }}</span>
              </div>
              <div class="swap-line">
                <span class="k">你将交出</span>
                <span v-for="b in s.target_shifts" :key="'out-' + b.id" class="pill outgoing">{{ briefLabel(b) }}</span>
              </div>
            </div>
            <span v-else>换班 #{{ s.id }}（发起人 #{{ s.initiator_id }}）</span>
            <div class="swap-actions">
              <el-button size="small" type="primary" @click="confirmSwap(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSwap(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
```

- [ ] **Step 4: 补样式**

把第 208-211 行的：

```css
.row { display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.hint { color: #909399; font-size: 12px; }
```

替换为：

```css
.row { display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.hint { color: #909399; font-size: 12px; }
.swap-row { align-items: flex-start; flex-wrap: wrap; gap: 8px; }
.swap-info { flex: 1; min-width: 200px; }
.swap-title { font-size: 13px; font-weight: 600; color: #303133; }
.swap-line { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; margin-top: 4px; font-size: 12px; }
.swap-line .k { color: #909399; flex: none; }
.pill { padding: 0 6px; border-radius: 3px; font-size: 11px; line-height: 18px; border: 1px solid #e4e7ed; }
.pill.incoming { background: #dcfce7; border-color: #86efac; color: #166534; }
.pill.outgoing { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.swap-actions { flex: none; margin-left: auto; }
```

- [ ] **Step 5: 构建验证**

Run:
```powershell
cd web
npm run build
```
Expected: 末尾出现 `✓ built in ...`，无 TS 报错。

- [ ] **Step 6: 自查黑话残留**

Run:
```powershell
cd web
Select-String -Path src\views\ChangesView.vue -Pattern "换班 #\{\{ s.id \}\}（发起人"
```
Expected: 只剩 1 处（`v-else` 降级分支），即结果中只应出现 1 行。

- [ ] **Step 7: 提交**

```powershell
git add web/src/api/types.ts web/src/views/ChangesView.vue
git commit -m "feat(changes): 换班待确认卡片展示两侧班次明细"
```

---

### Task 3: 部署与验证

**Files:** 无代码改动。

- [ ] **Step 1: 推送**

```powershell
git push origin master
```
Expected: 推送成功，远程 `master` 前进 2 个提交。

- [ ] **Step 2: 重建后端**

```powershell
ssh -p 11022 root@47.109.201.253 "cd /opt/duty-scheduler && git pull --ff-only 2>&1 | tail -2 && cd deploy && docker compose up -d --build backend 2>&1 | tail -3 && sleep 8 && docker compose ps backend"
```
Expected: `backend` 状态 `Up (healthy)`。

- [ ] **Step 3: 校验容器内代码已更新**

```powershell
ssh -p 11022 root@47.109.201.253 "cd /opt/duty-scheduler/deploy && docker compose exec -T backend grep -c 'initiator_shifts' app/schemas/swap.py"
```
Expected: 输出 `1`。

- [ ] **Step 4: 上传前端产物**

```powershell
ssh -p 11022 root@47.109.201.253 'rm -rf /tmp/dist'
scp -P 11022 -r web/dist root@47.109.201.253:/tmp
ssh -p 11022 root@47.109.201.253 'docker run --rm -v deploy_webdist:/out -v /tmp/dist:/src:ro alpine sh -c "rm -rf /out/* && cp -r /src/. /out/ && chmod -R a+rX /out"'
```
Expected: 退出码 0。**先删 `/tmp/dist` 再 scp**，否则 `scp -r` 会与旧产物合并，留下上一版带 hash 的陈旧文件。

- [ ] **Step 5: 校验产物内容**

```powershell
ssh -p 11022 root@47.109.201.253 'docker run --rm -v deploy_webdist:/out alpine sh -c "grep -rl 你将接手 /out/assets/*.js | wc -l"'
```
Expected: 输出 `1`。

- [ ] **Step 6: 线上走查（由用户执行，需要两个账号）**

用发起方账号（`libaiyun`）在 `/swaps/apply` 发起一单给任意同事，然后用**对方账号**登录打开「变更中心 → 待我确认」，逐条核对：

1. 卡片第一行是「某某 申请与你互换班次」，不再是 `换班 #12（发起人 #5）`。
2. 「你将接手」列出对方发起时选的那几天，绿色标签。
3. 「你将交出」列出自己在步骤②选的那几天，蓝色标签。
4. 日期按升序排列，格式为 `MM-DD 班次名`。
5. 浏览器网络面板里 `GET /swaps` 只有一次请求，响应体已含 `initiator_shifts` / `target_shifts`。
6. 390px 宽度（DevTools 设备模拟）下卡片不横向溢出，确认/拒绝按钮换行可见。

走查完成后清理测试数据：只删除 `status='pending'` 的该笔申请（`swap_items` → `messages` → `swap_requests`），不要动已 `effective` 的单。

- [ ] **Step 7: 汇报**

若 Step 6 由用户确认通过，本任务结束；无文件改动，不产生提交。

---

## 验收对照

| 规格条目 | 覆盖任务 |
| --- | --- |
| 3.1 `SwapShiftBrief` | Task 1 Step 3 |
| 3.2 `SwapOut` 补字段且带默认值 | Task 1 Step 3 |
| 3.3 `load_briefs` 三次 IN 查询、按日期排序 | Task 1 Step 4 |
| 3.4 6 个接口统一填充 | Task 1 Step 5 |
| 4.1 前端类型 | Task 2 Step 1 |
| 4.2 卡片三行 + 空数据降级 | Task 2 Step 2-3 |
| 4.3 样式与分色 | Task 2 Step 4 |
| 6.1-6.8 验收标准 | Task 1 Step 6-7、Task 2 Step 5、Task 3 Step 5-6 |
