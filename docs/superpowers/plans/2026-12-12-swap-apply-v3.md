# 换班申请页 v3（去配对、等量双选）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `/swaps/apply` 从「逐对配对」改成「选我的 N 个 + 选他的 N 个」的等量双选，并在后端补齐两侧等量与 target 唯一性校验。

**Architecture:** 后端只在 `create_swap` 增加一条集合校验（不改业务语义）；前端把配对状态机整体删除，用 `step` + `mine` / `theirs` 两个列表 + 由步骤推导的 `scopeIds` 控制日历渲染，确认步骤抽成独立的只读结果卡片组件。

**Tech Stack:** FastAPI + SQLAlchemy(async) + pytest（PostgreSQL 16）；Vue 3 `<script setup lang="ts">` + Element Plus + Vite + vue-tsc。

**规格：** `docs/superpowers/specs/2026-12-12-swap-apply-v3-design.md`

---

## 前置检查（开工前必须确认）

- [ ] **P1: 确认本地测试库可用**

Run:
```powershell
docker ps --format "{{.Names}}"
```

若报 `failed to connect to the docker API at npipe://...dockerDesktopLinuxEngine`，先手动启动 Docker Desktop，等托盘图标变绿后重跑。

若列表里没有 `duty-test-db`：
```powershell
docker run -d --name duty-test-db -e POSTGRES_USER=duty -e POSTGRES_PASSWORD=duty -e POSTGRES_DB=duty_test -p 5433:5432 postgres:16
```
若已有但已停止：
```powershell
docker start duty-test-db
```

Expected: `docker ps` 中能看到 `duty-test-db`，`5433->5432/tcp`。

- [ ] **P2: 确认后端测试基线通过**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py -v
```
Expected: `2 passed`（现有 `test_swap_confirm_effective` + 另一个用例；若数量不同，记录实际值，后续以「基线数 + 2」为准）。

- [ ] **P3: 确认前端构建基线通过**

Run:
```powershell
cd web
npm run build
```
Expected: 末尾 `✓ built in ...`，无 TS 报错。

---

## File Structure

| 文件 | 动作 | 职责 |
| --- | --- | --- |
| `backend/app/services/swap.py` | 修改 | `create_swap` 增加两侧等量 + target 唯一校验 |
| `backend/tests/test_swap.py` | 修改 | 覆盖「target 重复」400 与「2v2 合法」201 |
| `web/src/components/SwapCalendar.vue` | 修改 | 新增 `scopeIds` 过滤；删除 `expected` / `dim` / `disabled` 三态与 `disabledIds`、`step`、`targetId` 三个 prop |
| `web/src/components/SwapResultCard.vue` | 新建 | 步骤③的只读结果卡片（你交出 / 他交出 / 换完之后 / 会话说明 / 风险） |
| `web/src/views/SwapApplyView.vue` | 重写 | 三步流程状态机、scope 推导、同日风险计算、提交与幂等处理 |

不新建其他文件。不新增前端测试框架。

---

### Task 1: 后端补齐等量与唯一性校验

**Files:**
- Modify: `backend/app/services/swap.py:38-43`
- Test: `backend/tests/test_swap.py`

- [ ] **Step 1: 写失败测试**

在 `backend/tests/test_swap.py` 顶部 import 处把已有的 `from app.models import DutyShift, Person, Room, ShiftDefinition, Station` 改成：

```python
from sqlalchemy import select

from app.models import DutyShift, Person, Room, ShiftDefinition, Station, SwapRequest
```

在文件末尾追加：

```python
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
```

- [ ] **Step 2: 跑测试确认失败**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py -v
```
Expected: `test_swap_rejects_duplicate_target` FAIL，失败信息为 `assert 201 == 400`；`test_swap_equal_sets_ok` PASS。

- [ ] **Step 3: 补校验**

把 `backend/app/services/swap.py:38-43` 这一整段：

```python
    if not pairs or len({p.initiator_shift_id for p in pairs}) != len(pairs):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    initiator_ids = {p.initiator_shift_id for p in pairs}
    target_ids = {p.target_shift_id for p in pairs}
    if initiator_ids & target_ids:
        raise AppError("overlap", "双方班次不得重叠", 400)
```

替换为：

```python
    if not pairs or len({p.initiator_shift_id for p in pairs}) != len(pairs):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    initiator_ids = {p.initiator_shift_id for p in pairs}
    target_ids = {p.target_shift_id for p in pairs}
    # 两侧必须各自不重复且数量相等，否则无法构成一次等量互换
    if len(target_ids) != len(pairs) or len(initiator_ids) != len(target_ids):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    if initiator_ids & target_ids:
        raise AppError("overlap", "双方班次不得重叠", 400)
```

- [ ] **Step 4: 跑测试确认通过**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_swap.py -v
```
Expected: 全部 PASS（基线数 + 2）。

- [ ] **Step 5: 跑全量后端测试确保无回归**

Run:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```
Expected: 无 FAILED。

- [ ] **Step 6: 提交**

```powershell
git add backend/app/services/swap.py backend/tests/test_swap.py
git commit -m "fix(swap): 校验换班两侧班次数量相等且 target 不重复"
```

---

### Task 2: 新建结果卡片组件

**Files:**
- Create: `web/src/components/SwapResultCard.vue`

- [ ] **Step 1: 新建组件（完整内容）**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = defineProps<{
  mine: RosterItem[]
  theirs: RosterItem[]
  targetName: string
  warnings: string[]
}>()

function label(it: RosterItem): string {
  return `${dayjs(it.duty_date).format('MM-DD')} ${it.shift_name}`
}

const releasedText = computed(() => props.mine.map(label))
const receivedText = computed(() => props.theirs.map(label))
</script>

<template>
  <div class="card">
    <div class="section">
      <div class="title">你交出</div>
      <div class="chips">
        <span v-for="t in releasedText" :key="t" class="chip mine-chip">{{ t }}</span>
      </div>
    </div>

    <div class="section">
      <div class="title">{{ targetName }} 交出</div>
      <div class="chips">
        <span v-for="t in receivedText" :key="t" class="chip theirs-chip">{{ t }}</span>
      </div>
    </div>

    <div class="section">
      <div class="title">换完之后</div>
      <div class="line">你上 {{ receivedText.join('、') }}</div>
      <div class="line">{{ targetName }} 上 {{ releasedText.join('、') }}</div>
    </div>

    <div class="note">提交后需 {{ targetName }} 在变更中心确认，确认后生效</div>

    <div v-if="warnings.length > 0" class="warn">
      <div v-for="w in warnings" :key="w" class="warn-line">{{ w }}</div>
    </div>
  </div>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}
.section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.title {
  font-size: 12px;
  font-weight: 700;
  color: #303133;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.chip {
  font-size: 11px;
  line-height: 16px;
  padding: 1px 6px;
  border-radius: 3px;
  border: 1px solid #e4e7ed;
}
.mine-chip {
  background: #dbeafe;
  border-color: #93c5fd;
  color: #1e40af;
}
.theirs-chip {
  background: #dcfce7;
  border-color: #86efac;
  color: #166534;
}
.line {
  font-size: 12px;
  color: #606266;
  line-height: 18px;
}
.note {
  font-size: 11px;
  color: #909399;
  background: #f5f7fa;
  border-radius: 4px;
  padding: 5px 7px;
}
.warn {
  display: flex;
  flex-direction: column;
  gap: 3px;
  background: #fef0f0;
  border: 1px solid #fde2e2;
  border-radius: 4px;
  padding: 5px 7px;
}
.warn-line {
  font-size: 11px;
  color: #f56c6c;
  line-height: 16px;
}
</style>
```

- [ ] **Step 2: 构建验证**

Run:
```powershell
cd web
npm run build
```
Expected: `✓ built in ...`，无 TS 报错（该组件尚无引用，vue-tsc 仍会做类型检查）。

- [ ] **Step 3: 提交**

```powershell
git add web/src/components/SwapResultCard.vue
git commit -m "feat(swap): 新增换班结果预览卡片组件"
```

---

### Task 3: 日历按 scope 过滤 + 换班页改为等量双选

> 两个文件必须同一提交：`SwapCalendar` 删掉旧 prop 后，旧 `SwapApplyView` 会立刻编译失败。

**Files:**
- Modify: `web/src/components/SwapCalendar.vue`
- Rewrite: `web/src/views/SwapApplyView.vue`

- [ ] **Step 1: 改 `SwapCalendar.vue` 的 props**

把 `web/src/components/SwapCalendar.vue:7-16` 的：

```ts
const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  mineIds: Set<number>
  theirIds: Set<number>
  disabledIds: Set<number>
  targetId: number | null
  step: 'mine' | 'theirs' | 'confirm'
}>()
```

替换为：

```ts
const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  mineIds: Set<number>
  theirIds: Set<number>
  /** 只渲染这些班次；null 表示不过滤 */
  scopeIds: Set<number> | null
}>()
```

- [ ] **Step 2: 改 `itemsOf` 加过滤**

把 `web/src/components/SwapCalendar.vue:32-38` 的：

```ts
/** 当天全部班次（每人一条，独立点选），按开始时间排序 */
function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items
    .filter((i) => i.duty_date === key)
    .sort((a, b) => a.start_time.localeCompare(b.start_time) || a.shift_def_id - b.shift_def_id)
}
```

替换为：

```ts
/** 当天落在 scope 内的班次，按开始时间排序 */
function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  const scope = props.scopeIds
  return props.items
    .filter((i) => i.duty_date === key && (scope === null || scope.has(i.id)))
    .sort((a, b) => a.start_time.localeCompare(b.start_time) || a.shift_def_id - b.shift_def_id)
}
```

- [ ] **Step 3: 删掉 `isExpected` 与 `chipClass` 的 disabled 分支**

把 `web/src/components/SwapCalendar.vue:51-56` 的：

```ts
function chipClass(item: RosterItem): string {
  if (props.disabledIds.has(item.id)) return 'disabled'
  if (props.mineIds.has(item.id)) return 'mine'
  if (props.theirIds.has(item.id)) return 'theirs'
  return ''
}
```

替换为：

```ts
function chipClass(item: RosterItem): string {
  if (props.mineIds.has(item.id)) return 'mine'
  if (props.theirIds.has(item.id)) return 'theirs'
  return ''
}
```

再删掉 `web/src/components/SwapCalendar.vue:68-73` 整段：

```ts
/** 当前步骤下该班次是否为预期可点对象（仅用于视觉提示，真正校验在父组件） */
function isExpected(item: RosterItem): boolean {
  if (props.step === 'mine') return item.original_person_id === props.myId
  if (props.step === 'theirs' && props.targetId !== null) return item.original_person_id === props.targetId
  return false
}
```

- [ ] **Step 4: 改模板的 chip class 绑定**

把 `web/src/components/SwapCalendar.vue:104` 的：

```html
          :class="[chipClass(item), { expected: isExpected(item), dim: !isExpected(item) && chipClass(item) === '' }]"
```

替换为：

```html
          :class="chipClass(item)"
```

- [ ] **Step 5: 删掉不再使用的样式，并把基础态改成中性**

删除 `web/src/components/SwapCalendar.vue` 中的这一段（`.chip.expected` 与 `.chip.disabled`）：

```css
.chip.expected { outline: 1.5px dashed #409eff; outline-offset: 1px; }
.chip.dim { opacity: 0.55; }
.chip.disabled {
  border-color: #e4e7ed;
  border-left-color: #c0c4cc;
  border-style: dashed;
  background: #f5f7fa;
  color: #c0c4cc;
  cursor: not-allowed;
}
.chip.disabled:hover { box-shadow: none; }
```

保留 `.chip.mine` 与 `.chip.theirs`。

再把 `.chip` 基础态的这三行（原来未选中也用蓝色填充，步骤①里会和「已选」撞色）：

```css
  border: 1px solid #e4e7ed;
  border-left: 2px solid #409eff;
  border-radius: 3px;
  background: #ecf5ff;
  color: #409eff;
```

替换为：

```css
  border: 1px solid #dcdfe6;
  border-left: 2px solid #c0c4cc;
  border-radius: 3px;
  background: #fff;
  color: #606266;
```

- [ ] **Step 6: 重写 `SwapApplyView.vue`（完整内容，整文件覆盖）**

```vue
<script setup lang="ts">
import type { AxiosError } from 'axios'
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import SwapCalendar from '@/components/SwapCalendar.vue'
import SwapResultCard from '@/components/SwapResultCard.vue'
import { useAuthStore } from '@/stores/auth'

type Step = 'mine' | 'theirs' | 'confirm'
interface ApiErrorDetail { detail?: { code?: string } }

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const myId = computed(() => auth.user?.id ?? 0)

function parseMonth(raw: unknown): string {
  const value = typeof raw === 'string' ? raw : ''
  const m = /^(\d{4})-(\d{2})$/.exec(value)
  if (m && Number(m[2]) >= 1 && Number(m[2]) <= 12) return value
  return dayjs().format('YYYY-MM')
}
function gridRange(value: string): { from: string; to: string } {
  const first = dayjs(value + '-01')
  return {
    from: first.startOf('week').format('YYYY-MM-DD'),
    to: first.endOf('month').endOf('week').format('YYYY-MM-DD'),
  }
}

const month = ref(parseMonth(route.query.month))
const monthModel = computed({
  get: () => month.value,
  set: (v: string) => applyMonth(v),
})
const items = ref<RosterItem[]>([])
const step = ref<Step>('mine')
const mine = ref<RosterItem[]>([])
const theirs = ref<RosterItem[]>([])
const targetId = ref<number | null>(null)
const persons = ref<{ id: number; name: string }[]>([])
const loading = ref(false)
const submitting = ref(false)
const submitted = ref(false)

const preselectIds = (typeof route.query.shift === 'string' ? route.query.shift : '')
  .split(',')
  .map((v) => Number(v))
  .filter((n) => Number.isInteger(n) && n > 0)
let loadSeq = 0
let preselectApplied = false

// ============== 班次可用性（与后端 _valid_shift 对齐） ==============
function isAvailable(item: RosterItem): boolean {
  if (item.status !== 'scheduled') return false
  if (item.leave_request_id || item.coverage_id) return false
  if (item.mark !== 'none') return false
  let end = dayjs(`${item.duty_date} ${item.end_time}`)
  if (item.end_time <= item.start_time) end = end.add(1, 'day')
  return dayjs().isBefore(end)
}
function disableReason(item: RosterItem): string {
  if (item.status === 'leave_pending') return '该班次已有请假'
  if (item.status === 'covered') return '该班次已顶班'
  if (item.status === 'conflict') return '该班次存在冲突'
  if (item.leave_request_id) return '该班次已有请假'
  if (item.coverage_id) return '该班次已顶班'
  if (item.mark === 'swap') return '该班次换班中'
  if (item.mark === 'cover') return '该班次顶班中'
  if (item.mark === 'substitute') return '该班次代班中'
  return '该班次已结束或不可换'
}

// ============== 选择与派生 ==============
function sortKey(i: RosterItem): string {
  return i.duty_date + i.start_time
}
function toggle(list: Ref<RosterItem[]>, item: RosterItem): void {
  const idx = list.value.findIndex((x) => x.id === item.id)
  if (idx >= 0) list.value.splice(idx, 1)
  else list.value.push(item)
}

const mineSorted = computed(() => [...mine.value].sort((a, b) => sortKey(a).localeCompare(sortKey(b))))
const theirsSorted = computed(() => [...theirs.value].sort((a, b) => sortKey(a).localeCompare(sortKey(b))))
const mineIds = computed(() => new Set(mine.value.map((i) => i.id)))
const theirIds = computed(() => new Set(theirs.value.map((i) => i.id)))

const availables = computed(() => items.value.filter(isAvailable))
const myAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id === myId.value).map((i) => i.id)),
)
const otherAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id !== myId.value).map((i) => i.id)),
)
const targetAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id === targetId.value).map((i) => i.id)),
)

const scopeIds = computed<Set<number> | null>(() => {
  if (step.value === 'mine') return myAvailIds.value
  if (step.value === 'theirs') {
    const s = new Set(targetId.value === null ? otherAvailIds.value : targetAvailIds.value)
    for (const id of mineIds.value) s.add(id)
    return s
  }
  const s = new Set(mineIds.value)
  for (const id of theirIds.value) s.add(id)
  return s
})

const countMatched = computed(() => mine.value.length > 0 && theirs.value.length === mine.value.length)
const remainingNeed = computed(() => Math.max(0, mine.value.length - theirs.value.length))
const exceeded = computed(() => theirs.value.length > mine.value.length)
const targetName = computed(
  () => persons.value.find((p) => p.id === targetId.value)?.name ?? theirs.value[0]?.person_name ?? '对方',
)
const activeStep = computed(() => (step.value === 'mine' ? 0 : step.value === 'theirs' ? 1 : 2))

// ============== 同日双班风险（仅已加载月份） ==============
function dupDateLabels(dates: string[], make: (label: string) => string): string[] {
  const count = new Map<string, number>()
  for (const d of dates) count.set(d, (count.get(d) ?? 0) + 1)
  return [...count.entries()]
    .filter(([, n]) => n > 1)
    .map(([d]) => make(dayjs(d).format('MM-DD')))
}
const sameDayWarnings = computed<string[]>(() => {
  if (targetId.value === null) return []
  const myKeep = items.value.filter(
    (i) => i.original_person_id === myId.value && !mineIds.value.has(i.id),
  )
  const hisKeep = items.value.filter(
    (i) => i.original_person_id === targetId.value && !theirIds.value.has(i.id),
  )
  return [
    ...dupDateLabels(
      [...myKeep.map((i) => i.duty_date), ...theirs.value.map((i) => i.duty_date)],
      (d) => `你在 ${d} 当天将有两个班次`,
    ),
    ...dupDateLabels(
      [...hisKeep.map((i) => i.duty_date), ...mine.value.map((i) => i.duty_date)],
      (d) => `${targetName.value} 在 ${d} 当天将有两个班次`,
    ),
  ]
})

// ============== 数据加载 ==============
async function loadPersons() {
  try {
    const list: PersonOut[] = await api.persons()
    const scope = new Set<number>()
    for (const i of availables.value) scope.add(i.original_person_id)
    persons.value = list
      .filter((p) => p.status === 'active' && p.id !== myId.value)
      .map((p) => ({ id: p.id, name: p.name }))
      .sort((a, b) => Number(scope.has(b.id)) - Number(scope.has(a.id)))
  } catch { /* 下拉为空不影响主流程 */ }
}

async function loadMonth() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const { from, to } = gridRange(month.value)
    const res = await api.roster(from, to)
    if (seq !== loadSeq) return
    items.value = res
    if (!preselectApplied) {
      preselectApplied = true
      for (const id of preselectIds) {
        const it = items.value.find(
          (i) => i.id === id && i.original_person_id === myId.value && isAvailable(i),
        )
        if (it && !mine.value.some((m) => m.id === it.id)) mine.value.push(it)
      }
    }
  } catch {
    /* 错误提示由 axios 拦截器统一处理 */
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function applyMonth(next: string) {
  const m = /^(\d{4})-(\d{2})$/.exec(next)
  if (!m || Number(m[2]) < 1 || Number(m[2]) > 12) return
  if (next === month.value) return
  month.value = next
  loadMonth()
}
function gotoMonth(dir: number) {
  applyMonth(dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM'))
}
function gotoToday() {
  applyMonth(dayjs().format('YYYY-MM'))
}

// ============== 展示辅助 ==============
function label(it: RosterItem): string {
  return `${dayjs(it.duty_date).format('MM-DD')} ${it.shift_name}`
}
function goBack() {
  if (window.history.length > 1) router.back()
  else router.push({ name: 'roster' })
}

// ============== 日历点选 ==============
function onCalendarSelect(item: RosterItem) {
  if (submitted.value || step.value === 'confirm') return
  if (!isAvailable(item)) {
    ElMessage.warning(disableReason(item))
    return
  }
  if (step.value === 'mine') {
    if (item.original_person_id !== myId.value) {
      ElMessage.warning('步骤①只能选择自己的班次')
      return
    }
    toggle(mine, item)
    return
  }
  if (item.original_person_id === myId.value) return
  if (targetId.value === null) {
    targetId.value = item.original_person_id
    theirs.value = [item]
    return
  }
  if (item.original_person_id !== targetId.value) {
    ElMessage.warning(`已选定 ${targetName.value}，如需换人请用上方下拉`)
    return
  }
  toggle(theirs, item)
}

// ============== 列表与对方人编辑 ==============
function removeMine(m: RosterItem) {
  mine.value = mine.value.filter((x) => x.id !== m.id)
}
function removeTheir(t: RosterItem) {
  theirs.value = theirs.value.filter((x) => x.id !== t.id)
}
function clearAll() {
  mine.value = []
  theirs.value = []
  targetId.value = null
  step.value = 'mine'
}

function onTargetSelect(v: number | null | undefined) {
  onTargetChange(v ?? null)
}
function onTargetChange(val: number | null) {
  if (val === targetId.value) return
  if (theirs.value.length > 0) {
    ElMessageBox.confirm('切换对方人将清空已选的他方班次，是否继续？', '提示', { type: 'warning' })
      .then(() => {
        theirs.value = []
        targetId.value = val
      })
      .catch(() => { /* 保持不变 */ })
  } else {
    targetId.value = val
  }
}

// ============== 步骤与提交 ==============
function goStep(s: Step) {
  if (s === 'theirs' && mine.value.length === 0) {
    ElMessage.warning('请先选择至少 1 个自己的班次')
    return
  }
  if (s === 'confirm' && !countMatched.value) {
    ElMessage.warning(`请选择与你的 ${mine.value.length} 个班次数量相同的对方班次`)
    return
  }
  step.value = s
}

async function onSubmit() {
  if (submitted.value || submitting.value) return
  if (targetId.value === null || !countMatched.value) return
  const pairs = mineSorted.value.map((m, i) => ({
    initiator_shift_id: m.id,
    target_shift_id: theirsSorted.value[i].id,
  }))
  submitting.value = true
  try {
    await api.createSwap(targetId.value, pairs)
    submitted.value = true
    ElMessage.success('换班申请已提交，等待对方确认')
    router.replace({ name: 'roster' })
  } catch (e) {
    const err = e as AxiosError<ApiErrorDetail>
    if (err.response?.status === 409 && err.response.data?.detail?.code === 'duplicate_swap') {
      submitted.value = true
      ElMessage.warning('该换班申请已提交，请到变更中心查看')
      router.replace({ name: 'roster' })
    }
    /* 其他错误由 axios 拦截器提示，保留已选内容 */
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  loadMonth().then(() => loadPersons())
})
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- 顶栏 -->
    <div class="topbar">
      <div class="topbar-left">
        <el-button text @click="goBack">← 返回排班</el-button>
        <span class="title">发起换班</span>
      </div>
      <el-steps :active="activeStep" align-center finish-status="success" class="stepper">
        <el-step title="选我的班次" />
        <el-step title="选对方班次" />
        <el-step title="确认提交" />
      </el-steps>
      <div class="topbar-right">
        <el-button size="small" @click="gotoMonth(-1)">‹ 上月</el-button>
        <el-date-picker
          v-model="monthModel"
          type="month"
          value-format="YYYY-MM"
          :clearable="false"
          size="small"
          style="width: 140px"
        />
        <el-button size="small" @click="gotoMonth(1)">下月 ›</el-button>
        <el-button size="small" @click="gotoToday">回到本月</el-button>
      </div>
    </div>

    <div class="body">
      <!-- 左：操作面板 -->
      <div class="panel">
        <!-- ① 选我的 -->
        <template v-if="step === 'mine'">
          <div class="hint">点日历上你自己的班次，可多选（再点一次取消）</div>
          <div class="list">
            <div v-if="mineSorted.length === 0" class="empty">尚未选择班次</div>
            <div v-for="m in mineSorted" :key="m.id" class="row">
              <span class="tag mine-tag">{{ label(m) }}</span>
              <el-button text size="small" class="x" @click="removeMine(m)">×</el-button>
            </div>
          </div>
        </template>

        <!-- ② 选他的 -->
        <template v-else-if="step === 'theirs'">
          <div class="target-row">
            <span class="target-label">对方人：</span>
            <el-select
              :model-value="targetId"
              placeholder="选择对方人"
              clearable
              size="small"
              style="width: 150px"
              @update:model-value="onTargetSelect"
            >
              <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
          </div>
          <div class="count-line" :class="{ bad: theirs.length > 0 && !countMatched }">
            他的 {{ theirs.length }} / 你的 {{ mine.length }}
          </div>
          <div class="list">
            <div class="group-title">我的（{{ mine.length }}）</div>
            <div v-if="mineSorted.length === 0" class="empty">尚未选择班次</div>
            <div v-for="m in mineSorted" :key="m.id" class="row">
              <span class="tag mine-tag">{{ label(m) }}</span>
              <el-button text size="small" class="x" @click="removeMine(m)">×</el-button>
            </div>

            <div class="group-title">他的（{{ theirs.length }}）</div>
            <div v-if="theirsSorted.length === 0" class="empty">点日历上他的班次</div>
            <div v-for="t in theirsSorted" :key="t.id" class="row">
              <span class="tag theirs-tag">{{ t.person_name }}·{{ label(t) }}</span>
              <el-button text size="small" class="x" @click="removeTheir(t)">×</el-button>
            </div>
          </div>
          <div v-if="remainingNeed > 0" class="need">还需再选 {{ remainingNeed }} 个</div>
          <div v-else-if="exceeded" class="need bad">
            已超过你的 {{ mine.length }} 个，请取消多余的
          </div>
        </template>

        <!-- ③ 确认 -->
        <template v-else>
          <SwapResultCard
            :mine="mineSorted"
            :theirs="theirsSorted"
            :target-name="targetName"
            :warnings="sameDayWarnings"
          />
        </template>

        <div class="panel-foot">
          <span class="count">
            <template v-if="step === 'mine'">已选 {{ mine.length }} 个</template>
            <template v-else-if="step === 'theirs'">已选 {{ theirs.length }} / {{ mine.length }}</template>
            <template v-else>互换 {{ mine.length }} 个班次</template>
          </span>
          <div class="foot-actions">
            <el-button v-if="mine.length > 0 && step === 'mine'" text size="small" @click="clearAll">清空</el-button>
            <template v-if="step === 'mine'">
              <el-button type="primary" size="small" :disabled="mine.length === 0" @click="goStep('theirs')">
                下一步 →
              </el-button>
            </template>
            <template v-else-if="step === 'theirs'">
              <el-button size="small" @click="goStep('mine')">上一步</el-button>
              <el-button type="primary" size="small" :disabled="!countMatched" @click="goStep('confirm')">
                下一步 →
              </el-button>
            </template>
            <template v-else>
              <el-button size="small" @click="goStep('theirs')">上一步</el-button>
              <el-button type="primary" size="small" :loading="submitting" :disabled="submitted" @click="onSubmit">
                {{ submitted ? '已提交' : '提交换班' }}
              </el-button>
            </template>
          </div>
        </div>
      </div>

      <!-- 右：日历 -->
      <div class="cal-wrap">
        <div v-if="step === 'mine' && !loading && myAvailIds.size === 0" class="cal-empty">
          本月你没有可换的班次，试试切换月份或查看下月
        </div>
        <SwapCalendar
          v-else
          :month="month"
          :items="items"
          :my-id="myId"
          :mine-ids="mineIds"
          :their-ids="theirIds"
          :scope-ids="scopeIds"
          @select="onCalendarSelect"
        />
        <div class="legend">
          <span><i class="dot mine-dot"></i>我的（已选）</span>
          <span><i class="dot theirs-dot"></i>他的（已选）</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  height: 100%;
  box-sizing: border-box;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.topbar {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.topbar-left { display: flex; align-items: center; gap: 8px; }
.title { font-size: 15px; font-weight: 700; color: #303133; }
.stepper { flex: 1; max-width: 420px; min-width: 240px; }
.topbar-right { display: flex; align-items: center; gap: 4px; }
.body { flex: 1; min-height: 0; display: flex; gap: 10px; align-items: stretch; }
.panel {
  flex: 0 0 280px;
  min-height: 0;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.hint {
  flex: none;
  font-size: 12px;
  color: #606266;
  background: #ecf5ff;
  border: 1px solid #d9ecff;
  border-radius: 4px;
  padding: 6px 8px;
}
.target-row { flex: none; display: flex; align-items: center; gap: 4px; font-size: 13px; }
.target-label { color: #606266; flex: none; }
.count-line { flex: none; font-size: 12px; color: #606266; }
.count-line.bad { color: #f56c6c; font-weight: 600; }
.list { display: flex; flex-direction: column; gap: 4px; overflow-y: auto; flex: 1; min-height: 0; }
.group-title { font-size: 11px; color: #909399; margin-top: 4px; }
.empty { font-size: 12px; color: #c0c4cc; text-align: center; padding: 10px 0; }
.row { display: flex; align-items: center; gap: 4px; }
.tag {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  line-height: 18px;
  padding: 1px 6px;
  border-radius: 3px;
  border: 1px solid #e4e7ed;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mine-tag { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.theirs-tag { background: #dcfce7; border-color: #86efac; color: #166534; }
.x { color: #f56c6c; padding: 0 2px; flex: none; }
.need { flex: none; font-size: 11px; color: #e6a23c; }
.need.bad { color: #f56c6c; }
.panel-foot {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  border-top: 1px solid #ebeef5;
  padding-top: 7px;
}
.count { font-size: 12px; color: #606266; }
.foot-actions { display: flex; align-items: center; gap: 6px; }
.cal-wrap { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
.cal-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  color: #909399;
  background: #fff;
  border: 1px dashed #e4e7ed;
  border-radius: 8px;
}
.legend { flex: none; display: flex; gap: 14px; font-size: 11px; color: #606266; flex-wrap: wrap; }
.legend .dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  vertical-align: middle;
  margin-right: 4px;
}
.mine-dot { background: #dbeafe; border: 1px solid #93c5fd; }
.theirs-dot { background: #dcfce7; border: 1px solid #86efac; }
@media (max-width: 1024px) {
  .page { height: auto; padding: 8px 10px 12px; }
  .body { flex-direction: column; }
  .panel { flex: none; width: 100%; }
  .list { max-height: 180px; flex: none; }
  .stepper { order: 3; flex: 1 0 100%; max-width: none; margin-top: 4px; }
}
</style>
```

- [ ] **Step 7: 构建验证**

Run:
```powershell
cd web
npm run build
```
Expected: `✓ built in ...`，无 TS 报错。若提示 `Property 'disabledIds' does not exist`，说明第 1 步 props 未改全；若提示 `scopeIds` 缺失，说明模板未传。

- [ ] **Step 8: 自查残留**

Run:
```powershell
cd web
Select-String -Path src\views\SwapApplyView.vue,src\components\SwapCalendar.vue -Pattern "配对|⇄|pairs|isExpected|disabledIds|待配对"
```
Expected: 无输出。

- [ ] **Step 9: 提交**

```powershell
git add web/src/components/SwapCalendar.vue web/src/views/SwapApplyView.vue
git commit -m "refactor(swap): 换班页改为等量双选，去掉配对交互与配对映射 UI"
```

---

### Task 4: 部署与线上走查

**Files:** 无代码改动。

- [ ] **Step 1: 重建后端（swap.py 有改动）**

```powershell
ssh -p 11022 root@47.109.201.253 "cd /opt/duty-scheduler/deploy && docker compose up -d --build backend && sleep 5 && docker compose ps backend"
```
Expected: `backend` 状态 `Up (healthy)` 或 `Up`。

- [ ] **Step 2: 上传前端产物**

```powershell
cd C:\Users\11030\Documents\Trae-CN\temp_20261130_01
scp -P 11022 -r web/dist root@47.109.201.253:/tmp
ssh -p 11022 root@47.109.201.253 "docker run --rm -v deploy_webdist:/out -v /tmp/dist:/src:ro alpine sh -c 'rm -rf /out/* && cp -r /src/. /out/ && chmod -R a+rX /out'"
```
Expected: 无报错，退出码 0。

- [ ] **Step 3: 线上走查（登录 `libaiyun / 123456`）**

打开 `http://47.109.201.253/swaps/apply`，逐条核对：

1. 页面无「⇄」「待配对」「已配对 x / y」「改配下拉」。
2. 步骤① 日历只出现自己的可换班次；点选后左侧出现 `12-13 中班` 样式的条目，再点取消。
3. 步骤① 只选 1 个时「下一步」可点；不选时禁用。
4. 步骤② 未选人时日历出现其他人的可换班次；点某条后对方人被锁定、左侧「他的（1）」出现该条。
5. 步骤② 他的数量 < 你的数量时，「下一步」禁用且显示「还需再选 N 个」。
6. 步骤② 换成另一个人时弹二次确认，确认后他方已选清空。
7. 步骤③ 出现「你交出 / X 交出 / 换完之后」三段与「提交后需 X 在变更中心确认」。
8. 1366×700 与 390×760（DevTools 设备模拟）下均无横向滚动条。

- [ ] **Step 4: 真实提交校验（需用户明确同意后再做）**

若用户同意：提交一次等量换班，确认按钮变「已提交」并跳回排班页；随后清理测试数据。

注意：只清理 `status='pending'` 的申请。pending 状态下 `create_swap` 不写 `duty_shifts`，所以删掉申请即可完全还原；若已被对方确认（`effective`）则不要用这段 SQL（会留下已互换的班次）。

先用 here-string 写 SQL 文件：

```powershell
$sql = @'
DELETE FROM messages WHERE ref_type='swap' AND ref_id IN (
  SELECT id FROM swap_requests WHERE status='pending'
   AND initiator_id=(SELECT id FROM persons WHERE username='libaiyun'));
DELETE FROM swap_items WHERE swap_request_id IN (
  SELECT id FROM swap_requests WHERE status='pending'
   AND initiator_id=(SELECT id FROM persons WHERE username='libaiyun'));
DELETE FROM swap_requests WHERE status='pending'
   AND initiator_id=(SELECT id FROM persons WHERE username='libaiyun');
'@
Set-Content -Path cleanup.sql -Value $sql -Encoding utf8
scp -P 11022 cleanup.sql root@47.109.201.253:/tmp/cleanup.sql
ssh -p 11022 root@47.109.201.253 'cd /opt/duty-scheduler/deploy && docker compose exec -T postgres sh -c ''psql -U $POSTGRES_USER -d $POSTGRES_DB'' < /tmp/cleanup.sql'
Remove-Item cleanup.sql
```

Expected: 三条 `DELETE n`；最后一条 `DELETE 1`。

- [ ] **Step 5: 提交部署记录（无文件变更则跳过）**

若本任务未产生文件改动，不产生提交；直接向用户汇报走查结果。

---

## 验收对照

| 规格条目 | 覆盖任务 |
| --- | --- |
| 4.1 步骤①只渲染我的可换 + 空状态 | Task 3 Step 6（`scopeIds`、`cal-empty`） |
| 4.2 步骤②未选人可点选锁定、数量约束、换人二次确认 | Task 3 Step 6（`onCalendarSelect`、`remainingNeed`、`onTargetChange`） |
| 4.3 三步 scopeIds | Task 3 Step 1-2、Step 6（`scopeIds` computed） |
| 4.4 可换判定 | Task 3 Step 6（`isAvailable` 保持原样） |
| 4.5 同日双班提示 | Task 3 Step 6（`sameDayWarnings`）+ Task 2（`warnings` 渲染） |
| 4.6 提交、排序 zip、409 幂等 | Task 3 Step 6（`onSubmit`） |
| 5 后端等量/唯一性校验 | Task 1 |
| 6 删除清单 | Task 3 Step 3-6 |
| 8 验收 1-8 | Task 3 Step 7-8、Task 4 |
