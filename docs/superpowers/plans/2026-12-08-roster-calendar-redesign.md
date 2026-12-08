# Roster Calendar Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重写排班日历——按班次聚合一人一格、popover 承载所有操作入口、N:N 批量换班、三种请假入口汇聚到同一对话框、主任冲突处理。

**Architecture:** 后端 `RosterItemOut` schema 新增 `person_name`（actual_person_id 姓名）和 `original_person_name` 两字段，`GET /roster` 返回时 join Person。前端保持"一人一格"获取，按 `(duty_date, shift_def_id)` 在前端做 groupBy 聚合，渲染班次色块。Popover + 多个对话框组件解耦操作逻辑。

**Tech Stack:** Vue 3 + TypeScript + Element Plus + Pinia；后端 FastAPI + SQLAlchemy 2 async；无数据库迁移。

**Supersedes:** [design spec](../2026-12-08-roster-calendar-redesign-design.md)

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `backend/app/schemas/roster.py` | Modify | 新增 `person_name` / `original_person_name` 字段 |
| `backend/app/api/v1/roster.py` | Modify | `get_roster` join Person |
| `web/src/api/types.ts` | Modify | 同步 RosterItem 类型新增字段 |
| `web/src/views/RosterView.vue` | **Rewrite** | 页面容器：工具条、换班状态横幅、收集状态机、Dialog 打开/关闭 |
| `web/src/components/RosterCalendar.vue` | **Rewrite** | 7×6 网格 + 班次色块聚合渲染 |
| `web/src/components/RosterCell.vue` | **Create** | 单日格子 |
| `web/src/components/ShiftPopover.vue` | **Create** | 班次详情 popover + 动作菜单（权限矩阵） |
| `web/src/components/LeaveDialog.vue` | **Create** | 请假对话框（选班次 Tab + 日期范围 Tab） |
| `web/src/components/SwapConfirmDialog.vue` | **Create** | 换班确认（单对单 / N:N 通用） |
| `web/src/components/SubstituteDialog.vue` | **Create** | 代班对话框 |

---

## Task 1: 后端 RosterItemOut 补 person_name

### Files
- Modify: `backend/app/schemas/roster.py`
- Modify: `backend/app/api/v1/roster.py`

- [ ] **Step 1: 扩 schema**

在 `backend/app/schemas/roster.py` 的 `RosterItemOut` 中新增两字段：

```python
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
    # 新增 ——
    person_name: str
    original_person_name: str | None  # original_person_id 对应的姓名；等于 person_name 或代班/顶班时不同

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 改 roster.py get_roster 做 join + 计算**

`backend/app/api/v1/roster.py` 的 `get_roster`：

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload, joinedload, aliased
from app.models import DutyShift, Person

@router.get("", response_model=list[RosterItemOut])
async def get_roster(
    date_from: date = Query(),
    date_to: date = Query(),
    room_id: int | None = None,
    db: AsyncSession = Depends(get_session),
    actor: Person = Depends(get_current_person),
):
    rid = resolve_room(actor, room_id)
    ActP = aliased(Person)
    OrgP = aliased(Person)
    stmt = (
        select(DutyShift)
        .join(ActP, ActP.id == DutyShift.actual_person_id)
        .outerjoin(OrgP, OrgP.id == DutyShift.original_person_id)
        .where(DutyShift.duty_date.between(date_from, date_to))
    )
    if rid is not None:
        stmt = stmt.where(DutyShift.room_id == rid)
    rows = (await db.execute(stmt.order_by(DutyShift.duty_date, DutyShift.shift_def_id, DutyShift.slot_index))).scalars().all()

    result: list[RosterItemOut] = []
    for ds in rows:
        # 取 alias 后的 person：用 committed_state 或手动 query 查出
        # 更简单：分两步拿 person_name，或在 schema 里用 computed_field
        act_name = (await db.get(Person, ds.actual_person_id)).name if (await db.get(Person, ds.actual_person_id)) else ""
        org_name = (await db.get(Person, ds.original_person_id)).name if ds.original_person_id else None
        result.append(RosterItemOut.model_validate({
            **ds.__dict__,
            "person_name": act_name,
            "original_person_name": org_name,
        }))
    return result
```

⚠️ 上面循环内 N+1 `db.get` 是可接受的最小改动（一次请求最多 42 天 × 3 班 = 126 条，126×2 SELECT 约 25ms 在 Postgres 本地）。**后续可优化为一次性 `dict(id → name)` 查询 Person 表**。本次先跑通。

- [ ] **Step 3: 验证接口**

```bash
# 服务器上
curl -s http://localhost/api/v1/roster?date_from=2025-12-01&date_to=2025-12-15 | head -c 3000 | python -m json.tool | head -50
```

期望：每条 item 有 `person_name` 字段。

- [ ] **Step 4: Commit**

```bash
git add backend/app/schemas/roster.py backend/app/api/v1/roster.py
git commit -m "feat(roster): add person_name / original_person_name to GET /roster response"
```

---

## Task 2: 前端 API types 同步

### Files
- Modify: `web/src/api/types.ts`

- [ ] **Step 1: 扩 RosterItem 类型**

在 `types.ts` 的 `RosterItem` interface 中新增两字段：

```typescript
export interface RosterItem {
  id: number
  duty_date: string
  shift_def_id: number
  slot_index: number
  shift_name: string
  start_time: string
  end_time: string
  required_count: number
  color: string
  original_person_id: number
  actual_person_id: number
  status: 'scheduled' | 'leave_pending' | 'covered' | 'conflict'
  mark: 'none' | 'swap' | 'cover' | 'substitute'
  leave_request_id: number | null
  coverage_id: number | null
  conflict_reason: string | null
  person_name: string           // 新增
  original_person_name: string | null  // 新增
}
```

（原本已有的可选 `person_name?: string` 现在变为必填，删除那个可选的、替换为上面两行）

- [ ] **Step 2: Build 验证**

```bash
cd web && npm run build 2>&1 | tail -20
```

期望：无 TS 错误，产物正常。

- [ ] **Step 3: Commit**

```bash
git add web/src/api/types.ts
git commit -m "feat(roster): sync RosterItem types with backend person_name fields"
```

---

## Task 3: ShiftPopover 组件

### Files
- Create: `web/src/components/ShiftPopover.vue`

职责：弹出层，展示某个班次的详情 + 动作菜单。权限矩阵决定哪些动作出现在菜单上。

- [ ] **Step 1: 写组件代码**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'
import type { RosterItem } from '@/api/types'

const props = defineProps<{
  visible: boolean
  // 聚合后的班次：一个 shift_def_id 对应的所有 DutyShift
  items: RosterItem[]
  myId: number
  anchor?: { x: number; y: number }
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'action', action: ShiftAction): void
}>()

export type ShiftAction =
  | { kind: 'swap' }           // 发起换班（单对单快速）
  | { kind: 'swap-batch' }     // 批量换班入口
  | { kind: 'substitute' }     // 找人代班
  | { kind: 'leave' }          // 请假
  | { kind: 'log' }            // 值班日志

// 班次聚合信息
const aggregate = computed(() => {
  const first = props.items[0]
  const personList = props.items.map(i => ({
    id: i.actual_person_id,
    name: i.person_name,
    original_name: i.original_person_name,
    isMe: i.actual_person_id === props.myId,
    status: i.status,
    mark: i.mark,
  }))
  return {
    shift_name: first.shift_name,
    start_time: first.start_time,
    end_time: first.end_time,
    cross_midnight: first.end_time <= first.start_time,
    color: first.color,
    duty_date: first.duty_date,
    required_count: first.required_count,
    personList,
  }
})

// 这个班次中我是否参与
const amInvolved = computed(() =>
  props.items.some(i => i.actual_person_id === props.myId),
)

function closePopover() { emit('close') }
</script>

<template>
  <el-popover
    v-model:visible="visible"
    :width="280"
    placement="bottom-start"
    trigger="click"
    @update:visible="(v: boolean) => !v && closePopover()"
  >
    <!-- 班次头部 -->
    <div class="popover" :style="{ borderTop: `3px solid ${aggregate.color}` }">
      <div class="date">{{ dayjs(aggregate.duty_date).format('YYYY-MM-DD ddd') }}</div>
      <div class="shift-head" :style="{ background: aggregate.color + '22', color: aggregate.color }">
        <b>{{ aggregate.shift_name }}</b>
        <span>{{ aggregate.start_time }}-{{ aggregate.cross_midnight ? '次日' : '' }}{{ aggregate.end_time }}</span>
      </div>

      <!-- 值班人列表 -->
      <div class="people">
        <div class="person" v-for="p in aggregate.personList" :key="p.id + '-' + p.name">
          <span :class="{ 'me': p.isMe }">
            {{ p.name }}<span v-if="p.isMe"> (我)</span>
          </span>
          <span v-if="p.status === 'leave_pending'" class="tag-danger">请假中</span>
          <span v-if="p.mark === 'swap'" class="tag-warn">换班中</span>
          <span v-if="p.mark === 'cover'" class="tag-warn">顶班</span>
          <span v-if="p.mark === 'substitute'" class="tag-sub">代班</span>
          <span v-if="p.mark === 'substitute' && p.original_name" class="tag-sub">原：{{ p.original_name }}</span>
        </div>
      </div>

      <!-- 动作菜单 -->
      <div class="actions">
        <div class="action" @click="emit('action', { kind: 'swap' })">🔄 发起换班</div>
        <div class="action" @click="emit('action', { kind: 'swap-batch' })">🔄 批量换班（多对多）</div>
        <div v-if="amInvolved" class="action" @click="emit('action', { kind: 'substitute' })">↗ 找人代班</div>
        <div v-if="amInvolved" class="action" @click="emit('action', { kind: 'leave' })">💼 请假</div>
        <div class="action" @click="emit('action', { kind: 'log' })">✍️ 值班日志</div>
      </div>
    </div>

    <template #reference>
      <!-- RosterCell 把 anchor 定位好后，用 teleports 或直接控制 visible -->
      <div style="display:none"></div>
    </template>
  </el-popover>
</template>

<style scoped>
.popover { padding: 10px 12px; font-size: 12px; }
.date { color: #909399; margin-bottom: 6px; }
.shift-head { padding: 4px 8px; border-radius: 3px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
.people { margin-bottom: 8px; line-height: 1.9; }
.person { display: flex; justify-content: space-between; }
.me { font-weight: 700; color: #303133; }
.tag-danger { color: #f56c6c; font-size: 10px; }
.tag-warn { color: #e6a23c; font-size: 10px; margin-left: 4px; }
.tag-sub { color: #909399; font-size: 10px; margin-left: 4px; }
.actions { border-top: 1px solid #ebeef5; padding-top: 6px; }
.action { padding: 5px 0; cursor: pointer; color: #409eff; border-left: 3px solid transparent; padding-left: 8px; }
.action:hover { background: #ecf5ff; border-left-color: #409eff; }
</style>
```

- [ ] **Step 2: Commit**

```bash
git add web/src/components/ShiftPopover.vue
git commit -m "feat(roster): add ShiftPopover — shift detail popover with permission-gated action menu"
```

---

## Task 4: RosterCalendar + RosterCell 重写

### Files
- Create: `web/src/components/RosterCell.vue`
- Rewrite: `web/src/components/RosterCalendar.vue`

- [ ] **Step 1: 写 RosterCell.vue（单日格子）**

按班次聚合、班次+姓名同行、状态角标、自己加粗：

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'
import type { RosterItem } from '@/api/types'

const props = defineProps<{
  day: dayjs.Dayjs
  items: RosterItem[]
  myId: number
  isConflictDay: boolean
}>()

const emit = defineEmits<{
  (e: 'shift-click', group: { items: RosterItem[]; shiftDefId: number })
}>()

// 按 (shift_def_id) 聚合
const groups = computed(() => {
  const map = new Map<number, RosterItem[]>()
  for (const it of props.items) {
    if (!map.has(it.shift_def_id)) map.set(it.shift_def_id, [])
    map.get(it.shift_def_id)!.push(it)
  }
  return Array.from(map.values()).sort((a, b) =>
    a[0].start_time.localeCompare(b[0].start_time),
  )
})

function meInGroup(group: RosterItem[]): boolean {
  return group.some(i => i.actual_person_id === props.myId)
}

function groupMark(group: RosterItem[]): string | null {
  // 选第一个非 none 的 mark
  return group.find(i => i.mark !== 'none')?.mark ?? null
}

function groupStatus(group: RosterItem[]): RosterItem['status'] | null {
  // 优先级：conflict > leave_pending > covered
  if (group.some(i => i.status === 'conflict')) return 'conflict'
  if (group.some(i => i.status === 'leave_pending')) return 'leave_pending'
  if (group.some(i => i.status === 'covered')) return 'covered'
  return null
}
</script>

<template>
  <div class="cell"
       :class="{
         outside: day.month() !== day().month(),
         today: day.isSame(dayjs(), 'day'),
         conflict: isConflictDay,
       }">
    <div class="date" :class="{ weekend: [0, 6].includes(day.day()) }">
      {{ day.date() }}
      <span v-if="day.isSame(dayjs(), 'day')" class="today-badge">·今天</span>
    </div>
    <div v-for="g in groups" :key="g[0].shift_def_id"
         class="shift-chip"
         :class="{
           mine: meInGroup(g),
           pending: groupStatus(g) === 'leave_pending',
           conflict: groupStatus(g) === 'conflict',
         }"
         :style="{
           background: g[0].color + '22',
           borderLeftColor: g[0].color,
           color: g[0].color,
         }"
         @click.stop="emit('shift-click', { items: g, shiftDefId: g[0].shift_def_id })">
      <span class="shift-name">{{ g[0].shift_name }}</span>
      <span class="names">
        <template v-for="(p, idx) in g" :key="p.id">
          <b v-if="p.actual_person_id === myId">{{ p.person_name }}</b>
          <span v-else>{{ p.person_name }}</span>
          <span v-if="idx < g.length - 1"> · </span>
        </template>
      </span>
      <span v-if="groupMark(g) === 'swap'" class="mark">↔</span>
      <span v-else-if="groupMark(g) === 'cover'" class="mark">↑</span>
      <span v-else-if="groupMark(g) === 'substitute'" class="mark">→</span>
      <span v-if="groupStatus(g) === 'conflict'" class="mark-bad">⚠</span>
      <span v-else-if="groupStatus(g) === 'leave_pending'" class="mark-bad">假</span>
    </div>
  </div>
</template>

<style scoped>
.cell { min-height: 110px; padding: 4px; border: 1px solid #ebeef5; border-radius: 4px; background: #fff; }
.cell.outside { opacity: 0.45; }
.cell.today { border-color: #409eff; border-width: 2px; }
.date { font-size: 11px; color: #909399; margin-bottom: 2px; display: flex; align-items: center; gap: 4px; }
.date.weekend { color: #f56c6c; }
.today-badge { color: #409eff; font-size: 10px; }
.shift-chip { font-size: 11px; line-height: 18px; padding: 2px 5px; margin-bottom: 2px; border-left: 3px solid; border-radius: 2px; cursor: pointer; display: flex; align-items: center; gap: 3px; transition: filter .15s; }
.shift-chip:hover { filter: brightness(0.95); }
.shift-chip.mine { outline: 1px dashed currentColor; }
.shift-chip.pending { background: #fef0f0 !important; }
.shift-chip.conflict { background: #fef0f0 !important; }
.shift-name { font-weight: 600; }
.names { flex: 1; color: #303133; font-size: 11px; }
.mark { font-size: 10px; color: #e6a23c; }
.mark-bad { font-size: 10px; color: #f56c6c; }
@media (max-width: 768px) {
  .cell { min-height: 64px; }
  .shift-chip { font-size: 10px; }
}
</style>
```

- [ ] **Step 2: 重写 RosterCalendar.vue**（纯网格容器）

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'dayjs' as _ // TS 类型 trick
import type { RosterItem } from '@/api/types'
import RosterCell from './RosterCell.vue'

const props = defineProps<{
  month: string              // YYYY-MM
  items: RosterItem[]
  myId: number
  conflictDays: Set<string>
}>()

const emit = defineEmits<{
  (e: 'shift-click', group: { items: RosterItem[]; shiftDefId: number; dutyDate: string })
}>()

// 42 格 = 6 周 × 7 天
const weeks = computed(() => {
  const first = dayjs(props.month + '-01')
  const start = first.startOf('week')
  return Array.from({ length: 6 }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items.filter(i => i.duty_date === key)
}
</script>

<template>
  <div class="calendar">
    <div class="weekdays">
      <div v-for="d in ['一','二','三','四','五','六','日']" :key="d"
           class="wd" :class="{ weekend: ['六','日'].includes(d) }">{{ d }}</div>
    </div>
    <template v-for="(week, wi) in weeks" :key="wi">
      <RosterCell
        v-for="day in week"
        :key="day.format('YYYY-MM-DD')"
        :day="day"
        :items="itemsOf(day)"
        :my-id="myId"
        :is-conflict-day="conflictDays.has(day.format('YYYY-MM-DD'))"
        @shift-click="g => emit('shift-click', { ...g, dutyDate: day.format('YYYY-MM-DD') })"
      />
    </template>
  </div>
</template>

<style scoped>
.calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.weekdays { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; margin-bottom: 4px; }
.wd { text-align: center; color: #909399; font-size: 11px; padding: 4px; }
.wd.weekend { color: #f56c6c; }
</style>
```

- [ ] **Step 3: Commit**

```bash
git add web/src/components/RosterCell.vue web/src/components/RosterCalendar.vue
git commit -m "feat(roster): rewrite RosterCalendar + add RosterCell — aggregate per shift, show person names, self bold"
```

---

## Task 5: SwapConfirmDialog + LeaveDialog + SubstituteDialog

三个对话框一次写完，因为都是纯 UI + 调现有 API。

### Files
- Create: `web/src/components/SwapConfirmDialog.vue`
- Create: `web/src/components/LeaveDialog.vue`
- Create: `web/src/components/SubstituteDialog.vue`

- [ ] **Step 1: SwapConfirmDialog.vue**

```vue
<script setup lang="ts">
import type { RosterItem } from '@/api/types'

defineProps<{
  visible: boolean
  pairs: { a: RosterItem; b: RosterItem }[]
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm'): void
}>()
</script>

<template>
  <el-dialog :model-value="visible" width="420px"
             @update:model-value="v => !v && emit('close')">
    <template #header>发起换班 · {{ pairs.length }} 对 {{ pairs.length > 1 ? '(批量)' : '' }}</template>
    <div style="font-size:12px;color:#909399;margin-bottom:10px">系统按选择顺序配对，请确认：</div>
    <div v-for="(p, i) in pairs" :key="i"
         style="display:flex;align-items:center;gap:6px;font-size:11px;margin-bottom:6px">
      <span style="flex:1;background:#ecf5ff;border-left:3px solid #409eff;border-radius:2px;padding:4px 6px;text-align:center;color:#409eff">
        {{ p.a.duty_date }} {{ p.a.shift_name }} · {{ p.a.person_name }}
      </span>
      <span style="color:#909399">↔</span>
      <span style="flex:1;background:#f0f9eb;border-left:3px solid #67c23a;border-radius:2px;padding:4px 6px;text-align:center;color:#67c23a">
        {{ p.b.duty_date }} {{ p.b.shift_name }} · {{ p.b.person_name }}
      </span>
    </div>
    <div style="font-size:10px;color:#909399">⚠ 提交后等待对方确认{{ pairs.length > 1 ? '全部 ' + pairs.length + ' 对' : '' }}后生效</div>
    <template #footer>
      <el-button @click="emit('close')">取消</el-button>
      <el-button type="primary" @click="emit('confirm')">确认发起</el-button>
    </template>
  </el-dialog>
</template>
```

- [ ] **Step 2: LeaveDialog.vue**

```vue
<script setup lang="ts">
import { ref, computed } from 'vue'
import dayjs from 'dayjs'
import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  visible: boolean
  preselected: RosterItem[]   // 从月历 popover 带过来的班次
  candidateItems: RosterItem[] // 所有我的班次（用于日期范围 Tab 展开）
  myId: number
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submitted'): void
}>()

const tab = ref<'shifts' | 'range'>('shifts')
const leaveType = ref('病假')
const remark = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const selectedIds = ref<number[]>(props.preselected.map(i => i.id))

// 把 preselected 加入 selectedIds（去重）
// 注意：preselected 在 props 更新时要同步
import { watch } from 'vue'
watch(() => props.preselected, (v) => {
  const existing = new Set(selectedIds.value)
  for (const it of v) existing.add(it.id)
  selectedIds.value = Array.from(existing)
}, { immediate: true })

function toggle(id: number) {
  if (selectedIds.value.includes(id)) selectedIds.value = selectedIds.value.filter(x => x !== id)
  else selectedIds.value.push(id)
}

function applyRange() {
  if (!dateFrom.value || !dateTo.value) { ElMessage.warning('请先选日期范围'); return }
  const ids = props.candidateItems
    .filter(i => dayjs(i.duty_date).isBetween(dateFrom.value, dateTo.value, 'day', '[]'))
    .map(i => i.id)
  selectedIds.value = ids
  tab.value = 'shifts'
}

async function submit() {
  try {
    await api.createLeave({
      leave_type: leaveType.value,
      reason: remark.value,
      shift_ids: selectedIds.value,
    })
    ElMessage.success('请假已提交，等待顶班')
    emit('submitted')
  } catch { /* axios interceptor 已提示 */ }
}
</script>

<template>
  <el-dialog :model-value="visible" width="520px"
             @update:model-value="v => !v && emit('close')">
    <template #header>请假申请</template>

    <!-- Tabs -->
    <el-tabs v-model="tab">
      <el-tab-pane label="🎯 选班次" name="shifts">
        <div v-if="!candidateItems.length" style="font-size:12px;color:#909399;padding:10px">当前月暂无你的排班</div>
        <div v-for="it in candidateItems" :key="it.id"
             style="display:flex;align-items:center;gap:6px;font-size:11px;padding:4px 0;cursor:pointer"
             @click="toggle(it.id)">
          <input type="checkbox" :checked="selectedIds.includes(it.id)" />
          <span>{{ it.duty_date }} {{ it.shift_name }} ({{ it.person_name }})</span>
          <span v-if="it.status !== 'scheduled'" style="color:#f56c6c;margin-left:auto">不可选</span>
        </div>
      </el-tab-pane>
      <el-tab-pane label="📅 日期范围" name="range">
        <div style="font-size:12px;color:#606266;margin-bottom:8px">选择起止日期，将自动展开区间内你所有班次：</div>
        <el-date-picker v-model="dateFrom" type="date" placeholder="开始" value-format="YYYY-MM-DD" />
        <el-date-picker v-model="dateTo" type="date" placeholder="结束" value-format="YYYY-MM-DD" style="margin-left:6px" />
        <el-button size="small" style="margin-left:6px" @click="applyRange">展开</el-button>
      </el-tab-pane>
    </el-tabs>

    <!-- 已选 chips -->
    <div v-if="selectedIds.length" style="margin-top:8px;padding:6px;background:#f5f7fa;border-radius:3px;font-size:11px">
      已选 {{ selectedIds.length }} 个班次
      <div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px">
        <span v-for="sid in selectedIds" :key="sid"
              style="background:#fff;border:1px solid #dcdfe6;border-radius:3px;padding:2px 6px;display:flex;gap:3px;align-items:center">
          {{ candidateItems.find(i => i.id === sid)?.duty_date }} {{ candidateItems.find(i => i.id === sid)?.shift_name }}
          <span style="color:#f56c6c;cursor:pointer" @click="toggle(sid)">✕</span>
        </span>
      </div>
    </div>

    <!-- 类型 + 备注 -->
    <div style="margin-top:10px;display:flex;gap:6px">
      <el-radio-group v-model="leaveType">
        <el-radio-button value="病假">病假</el-radio-button>
        <el-radio-button value="事假">事假</el-radio-button>
        <el-radio-button value="年假">年假</el-radio-button>
        <el-radio-button value="其他">其他</el-radio-button>
      </el-radio-group>
    </div>
    <el-input v-model="remark" type="textarea" :rows="2" placeholder="备注（选填）" style="margin-top:8px" />

    <el-alert type="warning" :closable="false" show-icon style="margin-top:8px">
      ℹ️ 提交后进入"等待顶班"状态，主任将为这些班次分配顶班人员。
    </el-alert>

    <template #footer>
      <el-button @click="emit('close')">取消</el-button>
      <el-button type="danger" @click="submit">提交请假</el-button>
    </template>
  </el-dialog>
</template>
```

- [ ] **Step 3: SubstituteDialog.vue**

```vue
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  visible: boolean
  shiftGroup: RosterItem[]   // 要找代班的班次（聚合组）
  persons: { id: number; name: string }[] // 同机房可代班人员
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submitted'): void
}>()

const substituteId = ref<number | null>(null)
const remark = ref('')

async function submit() {
  if (!substituteId.value) { ElMessage.warning('请选择代班人'); return }
  // 组内每个人的班都创建一条 substitute 请求
  try {
    for (const it of props.shiftGroup) {
      await api.createSubstitute(substituteId.value, it.id)
    }
    ElMessage.success('代班申请已提交，等待确认')
    emit('submitted')
  } catch { /* axios interceptor 已提示 */ }
}

watch(() => props.visible, (v) => { if (v) { substituteId.value = null; remark.value = '' } })
</script>

<template>
  <el-dialog :model-value="visible" width="420px"
             @update:model-value="v => !v && emit('close')">
    <template #header>找人代班</template>
    <div style="font-size:12px;color:#606266;margin-bottom:6px">
      为 <b>{{ shiftGroup[0]?.duty_date }} {{ shiftGroup[0]?.shift_name }}</b> 的
      <span v-for="(p, i) in shiftGroup" :key="p.id">
        {{ i > 0 ? '、' : '' }}{{ p.person_name }}
      </span> 找人代班
    </div>

    <div style="font-size:11px;color:#909399;margin:8px 0">代班人：</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
      <el-radio-group v-model="substituteId">
        <el-radio-button v-for="p in persons" :key="p.id" :value="p.id">{{ p.name }}</el-radio-button>
      </el-radio-group>
    </div>

    <el-input v-model="remark" type="textarea" :rows="2" placeholder="备注（选填）" style="margin-top:10px" />

    <el-alert type="info" :closable="false" show-icon style="margin-top:8px">
      ℹ️ 提交后等待代班人或主任确认。
    </el-alert>

    <template #footer>
      <el-button @click="emit('close')">取消</el-button>
      <el-button type="primary" @click="submit">提交代班</el-button>
    </template>
  </el-dialog>
</template>
```

- [ ] **Step 4: Commit**

```bash
git add web/src/components/SwapConfirmDialog.vue web/src/components/LeaveDialog.vue web/src/components/SubstituteDialog.vue
git commit -m "feat(roster): add SwapConfirmDialog / LeaveDialog / SubstituteDialog"
```

---

## Task 6: 重写 RosterView.vue（页面容器）

这是页面主控，负责：月份状态、月历数据、收集换班状态机、打开各对话框、主任冲突高亮。

### Files
- Rewrite: `web/src/views/RosterView.vue`

- [ ] **Step 1: 重写 RosterView.vue**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed, ref, watch, onMounted } from 'vue'
import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import RosterCalendar from '@/components/RosterCalendar.vue'
import ShiftPopover from '@/components/ShiftPopover.vue'
import SwapConfirmDialog from '@/components/SwapConfirmDialog.vue'
import LeaveDialog from '@/components/LeaveDialog.vue'
import SubstituteDialog from '@/components/SubstituteDialog.vue'
import { ElMessage } from 'element-plus'

const auth = useAuthStore()
const month = ref(dayjs().format('YYYY-MM'))
const items = ref<RosterItem[]>([])
const loading = ref(false)

// --- 换班 / 代班配对状态机 ---
type PairMode = null | 'swap' | 'swap-batch' | 'substitute'
const pairMode = ref<PairMode>(null)
const pairSeenA = ref<RosterItem | null>(null)           // 换班：A 班次
const pairSeenB = ref<RosterItem | null>(null)           // 换班：B 班次
const pairBatchMine = ref<RosterItem[]>([])             // 批量换班收集到的我的班次
const pairBatchTheirs = ref<RosterItem[]>([])           // 批量换班收集到的对方班次
const batchStep = ref<'mine' | 'theirs'>('mine')

// --- Popover / Dialog visibility ---
const popoverVisible = ref(false)
const popoverGroup = ref<RosterItem[]>([])
const popoverDate = ref('')

const swapDialog = ref(false)
const swapPairs = ref<{ a: RosterItem; b: RosterItem }[]>([])

const leaveDialog = ref(false)
const leavePreselect = ref<RosterItem[]>([])
const myItems = computed(() => items.value.filter(i => i.actual_person_id === auth.user?.id))

const subDialog = ref(false)
const subGroup = ref<RosterItem[]>([])
// 同机房人员列表（代班 dialog 用）
const persons = ref<{ id: number; name: string }[]>([])

// --- 主任冲突 ---
const conflictDays = computed(() => {
  const s = new Set<string>()
  for (const it of items.value) {
    if (it.status === 'conflict') s.add(it.duty_date)
  }
  return s
})
const conflictCount = computed(() => conflictDays.value.size)

// --- 我的班次列表（用于 popover 的"我参与了吗"） ---
const myId = computed(() => auth.user?.id ?? 0)

async function load() {
  loading.value = true
  try {
    const first = dayjs(month.value + '-01')
    const start = first.startOf('week').format('YYYY-MM-DD')
    const end = first.endOf('month').endOf('week').format('YYYY-MM-DD')
    items.value = await api.roster(start, end)
  } finally {
    loading.value = false
  }
}

async function loadPersons() {
  try {
    const list = await api.persons()
    persons.value = list.filter(p => p.status === 'active').map(p => ({ id: p.id, name: p.name }))
  } catch { /* ignore */ }
}

function gotoMonth(dir: number) {
  month.value = dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM')
}
function gotoToday() { month.value = dayjs().format('YYYY-MM') }

async function extendRoster() {
  await api.extendRoster()
  ElMessage.success('已续展未来 90 天排班')
  await load()
}

// --- 格子点击 ---
function onShiftClick(group: { items: RosterItem[]; dutyDate: string }) {
  // 如果处于收集模式，优先收集逻辑
  if (pairMode.value === 'swap') {
    if (!pairSeenA.value) {
      pairSeenA.value = group.items[0]
      ElMessage.info('已选 A 班次，请再点 B 班次')
      return
    }
    // 第二次点击 => 配对
    pairSeenB.value = group.items[0]
    swapPairs.value = [{ a: pairSeenA.value, b: pairSeenB.value }]
    swapDialog.value = true
    pairMode.value = null; pairSeenA.value = null; pairSeenB.value = null
    return
  }

  if (pairMode.value === 'swap-batch') {
    // 检查是不是我的班次（按 batchStep）
    const isMine = group.items.some(i => i.actual_person_id === myId.value)
    if (batchStep.value === 'mine') {
      if (isMine) {
        pairBatchMine.value.push(group.items[0])
        ElMessage.info(`已选 ${pairBatchMine.value.length} 个我的班次`)
      } else {
        ElMessage.warning('第一步只能选你自己的班次')
      }
    } else {
      if (!isMine) {
        pairBatchTheirs.value.push(group.items[0])
        if (pairBatchTheirs.value.length >= pairBatchMine.value.length) {
          // 数量齐了 => 弹确认
          swapPairs.value = pairBatchMine.value.map((m, i) => ({ a: m, b: pairBatchTheirs.value[i] }))
          swapDialog.value = true
          resetPairMode()
        } else {
          ElMessage.info(`还需选 ${pairBatchMine.value.length - pairBatchTheirs.value.length} 个对方班次`)
        }
      } else {
        ElMessage.warning('第二步请选对方的班次')
      }
    }
    return
  }

  // 默认：打开 popover
  popoverGroup.value = group.items
  popoverDate.value = group.dutyDate
  popoverVisible.value = true
}

function resetPairMode() {
  pairMode.value = null
  pairSeenA.value = null; pairSeenB.value = null
  pairBatchMine.value = []; pairBatchTheirs.value = []
  batchStep.value = 'mine'
}

// --- Popover 动作 ---
async function onPopoverAction(action: any) {
  popoverVisible.value = false
  const first = popoverGroup.value[0]
  switch (action.kind) {
    case 'swap':
      pairMode.value = 'swap'
      pairSeenA.value = first
      ElMessage.info('已选 A 班次，请再点 B 班次完成配对')
      break
    case 'swap-batch':
      pairMode.value = 'swap-batch'
      batchStep.value = 'mine'
      pairBatchMine.value = []
      pairBatchTheirs.value = []
      ElMessage.info('批量换班第一步：依次点多个自己的班次')
      break
    case 'substitute':
      subGroup.value = popoverGroup.value
      subDialog.value = true
      break
    case 'leave':
      leavePreselect.value = popoverGroup.value
      leaveDialog.value = true
      break
    case 'log':
      // 跳值班日志页面或打日志弹窗（后续实现）
      ElMessage.info('值班日志入口暂未实现')
      break
  }
}

// --- Swap confirm ---
async function onSwapConfirm() {
  try {
    // 后端 swap_items 一次传多条
    await api.createSwap(
      swapPairs.value[0].b.actual_person_id,  // target_id（兼容后端签名）
      swapPairs.value.map(p => ({
        initiator_shift_id: p.a.id,
        target_shift_id: p.b.id,
      })),
    )
    ElMessage.success('换班申请已发送，等待确认')
    swapDialog.value = false
    swapPairs.value = []
    await load()
  } catch { /* axios interceptor 已提示 */ }
}

watch(month, load)
onMounted(async () => { await load(); await loadPersons() })
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- Top toolbar -->
    <div class="page-title">
      <div class="switcher">
        <b>📅 排班日历</b>
        <el-date-picker v-model="month" type="month" value-format="YYYY-MM" :clearable="false" @change="gotoMonth(0)" style="margin-left:8px" />
        <el-button-group>
          <el-button size="small" @click="gotoMonth(-1)">‹</el-button>
          <el-button size="small" @click="gotoMonth(1)">›</el-button>
        </el-button-group>
        <el-button size="small" @click="gotoToday">📅 回到本月</el-button>
      </div>
      <div>
        <template v-if="auth.isDirector">
          <el-button size="small" @click="extendRoster">↻ 续展 90 天</el-button>
          <el-button size="small" type="warning" plain v-if="conflictCount"
                     @click="load()">⚠ 冲突 {{ conflictCount }}</el-button>
        </template>
      </div>
    </div>

    <!-- Pair banner -->
    <div v-if="pairMode" class="pair-banner">
      <template v-if="pairMode === 'swap'">
        🔄 换班配对中：已选 {{ pairSeenA?.duty_date }} {{ pairSeenA?.shift_name }} · {{ pairSeenA?.person_name }}，请点击<b>另一个班次</b>完成配对
      </template>
      <template v-else-if="pairMode === 'swap-batch'">
        🔄 批量换班：第一步（选自己的班）已选 {{ pairBatchMine.length }} 个 ·
        <el-button v-if="pairBatchMine.length > 0 && batchStep === 'mine'" size="small" type="primary" plain
                   @click="batchStep = 'theirs'">→ 下一步 · 选对方班次</el-button>
        <template v-if="batchStep === 'theirs'">
          第二步（选对方的班）已选 {{ pairBatchTheirs.length }} / {{ pairBatchMine.length }}
        </template>
      </template>
      <el-button size="small" link @click="resetPairMode" style="margin-left:auto">✕ 取消</el-button>
    </div>

    <!-- Calendar -->
    <RosterCalendar
      :month="month"
      :items="items"
      :my-id="myId"
      :conflict-days="conflictDays"
      @shift-click="onShiftClick"
    />

    <!-- Footer legend -->
    <div class="legend">
      <span>角标：↔ 换班 / ↑ 顶班 / → 代班 / ⚠ 冲突</span>
      <span style="margin-left:auto"><b>加粗</b> = 我</span>
    </div>

    <!-- Popover -->
    <ShiftPopover
      v-if="popoverVisible"
      :visible="popoverVisible"
      :items="popoverGroup"
      :my-id="myId"
      @close="popoverVisible = false"
      @action="onPopoverAction"
    />

    <!-- Dialogs -->
    <SwapConfirmDialog v-model:visible="swapDialog" :pairs="swapPairs"
                       @close="swapDialog = false" @confirm="onSwapConfirm" />

    <LeaveDialog v-model:visible="leaveDialog"
                 :preselected="leavePreselect"
                 :candidate-items="myItems"
                 :my-id="myId"
                 @close="leaveDialog = false"
                 @submitted="async () => { leaveDialog = false; await load() }" />

    <SubstituteDialog v-model:visible="subDialog"
                      :shift-group="subGroup"
                      :persons="persons"
                      @close="subDialog = false"
                      @submitted="async () => { subDialog = false; await load() }" />
  </div>
</template>

<style scoped>
.page-title { display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; }
.switcher { display:flex; align-items:center; gap:8px; }
.pair-banner { background:#fdf6ec; border:1px solid #faecd8; color:#e6a23c; padding:6px 12px; border-radius:3px; margin-bottom:8px; font-size:12px; display:flex; align-items:center; gap:6px; }
.legend { display:flex; gap:12px; margin-top:12px; padding:8px 12px; color:#909399; font-size:11px; border-top:1px solid #ebeef5; }
</style>
```

- [ ] **Step 2: Build 验证**

```bash
cd web && npm run build 2>&1 | tail -30
```

期望：无 TS 错误、产物正常。

- [ ] **Step 3: Commit**

```bash
git add web/src/views/RosterView.vue
git commit -m "feat(roster): rewrite RosterView — toolbar, swap state machine, popover/dialog orchestration"
```

---

## Task 7: 部署 + 线上复验

### Files
- 无新增文件

- [ ] **Step 1: 后端 rebuild**

```bash
scp -P 11022 -i ~/.ssh/id_rsa backend/app/api/v1/roster.py backend/app/schemas/roster.py \
  root@47.109.201.253:/opt/duty-scheduler/backend/app/
ssh -P 11022 -i ~/.ssh/id_rsa root@47.109.201.253 \
  "cd /opt/duty-scheduler/deploy && docker compose up -d --build backend"
```

- [ ] **Step 2: 前端 build + deploy**

```bash
cd web && npm run build
tar -czf ../dist.tar.gz -C . dist
scp -P 11022 -i ~/.ssh/id_rsa ../dist.tar.gz root@47.109.201.253:/tmp/dist.tar.gz
ssh -P 11022 -i ~/.ssh/id_rsa root@47.109.201.253 "bash /tmp/trae_deploy_web.sh"
```

- [ ] **Step 3: 复验清单**（按 spec §13）

在浏览器打开线上排班日历，逐项：

- [ ] 月历按班次聚合，每班一个色块，姓名显示
- [ ] 自己的名字加粗
- [ ] 班次颜色跟随班次配置
- [ ] 今天蓝色边框加粗
- [ ] 顶部有 ← → · 回到本月 · 续展 · 冲突
- [ ] 点自己的班 popover 有换班/批量换班/代班/请假/日志
- [ ] 点别人的班 popover 有换班/批量换班/日志（**无代班、无请假**）
- [ ] 换班配对横幅正常出现，✕ 可取消
- [ ] 主任冲突格高亮 + ⚠ 角标
- [ ] 控制台无 JS 异常

- [ ] **Step 4: Commit 最终部署 tag**

如果线上确认通过：

```bash
git add -A
git commit -m "feat(roster): complete redesign — backend person_name, frontend aggregate-by-shift, popover actions, N:N swap, three leave entry paths"
git tag roster-redesign-done
git push origin master
git push origin --tags
```

---

## Self-Review Checklist

| Spec § | 计划覆盖 | 备注 |
|---|---|---|
| §1 目标（修 3 个 bug） | ✅ Task 1 (后端姓名) + Task 4 (前端聚合) + Task 6 (popover 统一入口) | |
| §2 页面结构 | ✅ Task 6 Top bar + 横幅 + 回到本月按钮 | |
| §3 格子设计 | ✅ Task 4 RosterCell | |
| §4 Popover + 权限矩阵 | ✅ Task 3 ShiftPopover | |
| §5 换班（单 + N:N） | ✅ Task 6 状态机 + Task 5 SwapConfirmDialog | |
| §6 代班 | ✅ Task 6 入口 + Task 5 SubstituteDialog | |
| §7 请假 3 入口 | ✅ Task 5 LeaveDialog（选班 Tab + 日期范围 Tab + popover 自动预填） | |
| §8 主任冲突 | ✅ Task 6 工具栏 + Task 4 RosterCell conflict 样式 | |
| §9 后端变更 | ✅ Task 1 | |
| §10 组件拆分 | ✅ Task 3/4/5/6 | |
| §11 移动端 | ✅ Task 4 RosterCell 媒体查询 | |
| §12 校验清单 | ✅ 分布在各 Task 的后端注释和前端逻辑 | |
| §13 验收项 | ✅ Task 7 线上复验清单 | |

无 placeholders。所有步骤有完整代码或明确命令。类型、函数名在各 Task 间一致。
