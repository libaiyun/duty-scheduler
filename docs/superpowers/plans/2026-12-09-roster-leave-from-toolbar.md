# 排班日历 · 顶部发起请假 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在排班日历工具栏新增 operator 专属「发起请假」入口，请假时日历只显示本人班次并支持点选，右侧抽屉支持日历点选与日期范围跨月查询，不可请班次置灰并显示后端原因。

**Architecture:** 前端纯改造。`RosterView` 持有请假模式状态（`leaveMode` / `leaveSelected` / options），并把过滤后的 items 与已选/禁用映射下发给 `RosterCalendar` → `RosterCell`；新增 `LeaveDrawer` 组件替换原 `LeaveDialog`，两个入口（工具栏、班次 popover）共用。可请/不可请数据来自已有 `GET /api/v1/leaves/options`，提交仍用 `POST /api/v1/leaves`，无后端与数据库改动。

**Tech Stack:** Vue 3 + TypeScript + Element Plus + Pinia + Vite（`vue-tsc --noEmit` 做类型校验）；Web 目录无自动化测试框架，验证以类型检查、构建与浏览器手工验收为准。

**Supersedes:** [design spec](../specs/2026-12-09-roster-leave-from-toolbar-design.md)

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `web/src/api/types.ts` | Modify | 新增 `LeavePick` 类型（抽屉/日历共用的已选班次最小结构） |
| `web/src/stores/auth.ts` | Modify | 新增 `isOperator` 计算属性 |
| `web/src/components/ShiftPopover.vue` | Modify | 「请假」动作仅 operator 且有本人班次时显示 |
| `web/src/components/RosterCell.vue` | Modify | 请假模式下的已选高亮、不可请置灰与原因 title |
| `web/src/components/RosterCalendar.vue` | Modify | 透传请假相关 props |
| `web/src/components/LeaveDrawer.vue` | **Create** | 右侧请假抽屉：范围查询、可请/不可请列表、已选清单、类型/备注/提交 |
| `web/src/components/LeaveDialog.vue` | **Delete**（Task 4） | 被 LeaveDrawer 取代 |
| `web/src/views/RosterView.vue` | Modify | 工具栏按钮、请假模式状态机、options 拉取、点击分支、互斥、抽屉接线 |

独有约束：

- 请假可用性判断一律用 `original_person_id === myId`（后端 `create_leave` 校验的是原值班人）。
- 多人共用班次在请假模式下整组保留，其他同事姓名照常显示，仅隐藏与本人无关的班次。
- 日历标注只对当前已查询范围内的班次生效；未出现在 options 结果中的班次按可请处理，最终以后端提交校验为准。

---

## Task 1: 类型、auth store 与 popover 权限

**Files:**
- Modify: `web/src/api/types.ts`（`LeaveOption` 定义之后）
- Modify: `web/src/stores/auth.ts`
- Modify: `web/src/components/ShiftPopover.vue`
- Modify: `web/src/views/RosterView.vue`（仅模板传参）

- [ ] **Step 1: 在 types.ts 新增 LeavePick**

在 `LeaveOption` 接口后面新增：

```ts
export interface LeavePick {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
}
```

- [ ] **Step 2: auth store 增加 isOperator**

在 `web/src/stores/auth.ts` 中 `isDirector` 之后新增：

```ts
const isOperator = computed(() => user.value?.role === 'operator')
```

并修改 return：

```ts
return { user, isLoggedIn, isDirector, isAdmin, isOperator, canManage, login, logout }
```

- [ ] **Step 3: ShiftPopover 只对 operator 显示请假**

props 增加必填布尔值：

```ts
const props = defineProps<{
  visible: boolean
  items: RosterItem[]
  myId: number
  canRequestLeave: boolean
  style?: Record<string, string>
}>()
```

新增计算属性（放在 `amInvolved` 之后）：

```ts
/** 请假只能作用于本人的原值班班次 */
const hasMyLeaveSlot = computed(() =>
  props.items.some((item) => item.original_person_id === props.myId),
)
```

修改 `actions` 计算属性中请假的分支：

```ts
if (amInvolved.value) {
  list.push({ kind: 'substitute', label: '找人代班', icon: '↗' })
}
if (props.canRequestLeave && hasMyLeaveSlot.value) {
  list.push({ kind: 'leave', label: '请假', icon: '💼' })
}
list.push({ kind: 'log', label: '值班日志', icon: '✍️' })
```

- [ ] **Step 4: RosterView 传入 canRequestLeave**

在模板 `<ShiftPopover ...>` 上新增一行：

```vue
:can-request-leave="auth.isOperator"
```

- [ ] **Step 5: 类型检查 + 构建**

Run:

```powershell
npm --prefix web run build
```

Expected: `vue-tsc` 无报错，`vite build` 成功。

- [ ] **Step 6: 提交**

```powershell
git add web/src/api/types.ts web/src/stores/auth.ts web/src/components/ShiftPopover.vue web/src/views/RosterView.vue
git commit -m "feat(roster): gate leave action to operators and add LeavePick type"
```

---

## Task 2: 日历单元格支持请假模式渲染

**Files:**
- Modify: `web/src/components/RosterCell.vue`
- Modify: `web/src/components/RosterCalendar.vue`

- [ ] **Step 1: RosterCell 扩展 props**

将 `defineProps` 替换为：

```ts
const props = withDefaults(defineProps<{
  day: dayjs.Dayjs
  items: RosterItem[]
  myId: number
  monthStart: dayjs.Dayjs
  highlightedKeys: Set<string>
  leaveMode?: boolean
  leaveSelectedIds?: Set<number>
  leaveDisabled?: Map<number, string>
}>(), {
  leaveMode: false,
  leaveSelectedIds: () => new Set<number>(),
  leaveDisabled: () => new Map<number, string>(),
})
```

- [ ] **Step 2: 增加请假辅助函数**

放在 `hasMe` 之后：

```ts
/** 该 group 中属于本人原值班的条目 */
function myItemsOf(group: RosterItem[]): RosterItem[] {
  return group.filter((p) => p.original_person_id === props.myId)
}

/** 该 group 是否已加入请假清单 */
function isLeaveSelected(group: RosterItem[]): boolean {
  if (!props.leaveMode) return false
  return myItemsOf(group).some((p) => props.leaveSelectedIds.has(p.id))
}

/** 该 group 中本人班次是否全部不可请，返回原因 */
function leaveDisabledReason(group: RosterItem[]): string {
  if (!props.leaveMode) return ''
  const mine = myItemsOf(group)
  if (!mine.length) return ''
  const disabled = mine.filter((p) => props.leaveDisabled.has(p.id))
  if (disabled.length !== mine.length) return ''
  return props.leaveDisabled.get(disabled[0].id) ?? ''
}

/** chip 的 tooltip：请假模式下追加不可请原因 */
function chipTitle(group: RosterItem[]): string {
  const time = `${group[0].shift_name} ${group[0].start_time}-${group[0].end_time <= group[0].start_time ? '次日' : ''}${group[0].end_time}`
  const reason = leaveDisabledReason(group)
  return reason ? `${time}（${reason}）` : time
}
```

- [ ] **Step 3: 更新 chip 的 class 与 title**

将 `RosterCell.vue` 模板里的 chip 改为：

```vue
<div v-for="group in groups" :key="group[0].shift_def_id"
     class="chip" :class="{
       mine: hasMe(group),
       highlighted: highlightedKeys.has(day.format('YYYY-MM-DD') + '-' + group[0].shift_def_id),
       'leave-selected': isLeaveSelected(group),
       'leave-disabled': !!leaveDisabledReason(group),
     }"
     :style="chipStyle(group)"
     :title="chipTitle(group)"
     @click="onChipClick(group, $event)">
```

- [ ] **Step 4: 新增样式**

在 `.chip.highlighted` 规则之后追加：

```css
.chip.leave-selected {
  outline: 2px solid #e6a23c;
  outline-offset: 1px;
  box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25);
}

.chip.leave-disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.chip.leave-disabled:hover {
  transform: none;
  box-shadow: none;
}
```

- [ ] **Step 5: RosterCalendar 透传 props**

修改 `defineProps`：

```ts
const props = withDefaults(defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  highlightedKeys: Set<string>
  leaveMode?: boolean
  leaveSelectedIds?: Set<number>
  leaveDisabled?: Map<number, string>
}>(), {
  leaveMode: false,
  leaveSelectedIds: () => new Set<number>(),
  leaveDisabled: () => new Map<number, string>(),
})
```

模板中 `RosterCell` 增加三个属性：

```vue
:leave-mode="leaveMode"
:leave-selected-ids="leaveSelectedIds"
:leave-disabled="leaveDisabled"
```

- [ ] **Step 6: 构建**

Run:

```powershell
npm --prefix web run build
```

Expected: 成功，页面行为与改动前一致（尚未启用请假模式）。

- [ ] **Step 7: 提交**

```powershell
git add web/src/components/RosterCell.vue web/src/components/RosterCalendar.vue
git commit -m "feat(roster): support leave-mode highlight and disabled styles in calendar cells"
```

---

## Task 3: 新增 LeaveDrawer 组件

**Files:**
- Create: `web/src/components/LeaveDrawer.vue`

- [ ] **Step 1: 创建组件**

完整写入 `web/src/components/LeaveDrawer.vue`：

```vue
<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { LeaveOption, LeavePick } from '@/api/types'

const props = defineProps<{
  visible: boolean
  selected: LeavePick[]
  available: LeaveOption[]
  skipped: LeaveOption[]
  loading: boolean
  submitting: boolean
  rangeFrom: string
  rangeTo: string
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'toggle', pick: LeavePick): void
  (e: 'query', range: { from: string; to: string }): void
  (e: 'submit', payload: { leaveType: string; reason: string }): void
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const leaveType = ref('病假')
const remark = ref('')
const from = ref('')
const to = ref('')

const leaveTypes = ['病假', '事假', '年假', '婚假', '产假', '丧假', '其他']

const isNarrow = ref(window.innerWidth < 768)
const drawerSize = computed(() => (isNarrow.value ? '100%' : '480px'))

function onResize() {
  isNarrow.value = window.innerWidth < 768
}
onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => window.removeEventListener('resize', onResize))

watch(() => props.visible, (v) => {
  if (v) {
    leaveType.value = '病假'
    remark.value = ''
    from.value = props.rangeFrom
    to.value = props.rangeTo
  }
})

watch([() => props.rangeFrom, () => props.rangeTo], ([f, t]) => {
  if (props.visible) {
    from.value = f
    to.value = t
  }
})

const selectedIds = computed(() => new Set(props.selected.map((p) => p.duty_shift_id)))

function isSelected(id: number): boolean {
  return selectedIds.value.has(id)
}

function optionToPick(o: LeaveOption): LeavePick {
  return {
    duty_shift_id: o.duty_shift_id,
    duty_date: o.duty_date,
    shift_name: o.shift_name,
    start_time: o.start_time,
    end_time: o.end_time,
  }
}

function toggleOption(o: LeaveOption) {
  emit('toggle', optionToPick(o))
}

function removePick(p: LeavePick) {
  emit('toggle', p)
}

function query() {
  if (!from.value || !to.value) return
  emit('query', { from: from.value, to: to.value })
}

function submit() {
  if (!props.selected.length || props.submitting) return
  emit('submit', { leaveType: leaveType.value, reason: remark.value })
}
</script>

<template>
  <el-drawer
    v-model="dialogVisible"
    direction="rtl"
    :size="drawerSize"
    :close-on-click-modal="false"
    class="leave-drawer"
  >
    <template #header>
      <div>
        <div class="drawer-title">请假申请</div>
        <div class="drawer-sub">日历仅显示你的班次，可直接点选</div>
      </div>
    </template>

    <div class="section">
      <div class="section-title">按日期范围查找</div>
      <div class="range-row">
        <el-date-picker v-model="from" type="date" placeholder="开始日期" value-format="YYYY-MM-DD" size="small" style="width: 132px" />
        <span>至</span>
        <el-date-picker v-model="to" type="date" placeholder="结束日期" value-format="YYYY-MM-DD" size="small" style="width: 132px" />
        <el-button size="small" type="primary" plain :disabled="!from || !to || loading" @click="query">查询</el-button>
      </div>
    </div>

    <div class="section">
      <div class="section-title">可请班次（{{ available.length }}）</div>
      <div v-if="loading" class="hint">加载中…</div>
      <div v-else-if="!available.length && !skipped.length" class="hint">该范围内暂无你的班次</div>
      <div v-else-if="!available.length" class="hint">该范围内没有可请班次</div>
      <div v-for="o in available" :key="o.duty_shift_id" class="option-row" @click="toggleOption(o)">
        <el-checkbox :model-value="isSelected(o.duty_shift_id)" style="pointer-events: none" />
        <span class="option-text">{{ o.duty_date }} {{ o.shift_name }}</span>
        <span class="option-time">{{ o.start_time }}-{{ o.end_time }}</span>
      </div>
    </div>

    <div v-if="skipped.length" class="section">
      <div class="section-title">不可请班次（{{ skipped.length }}）</div>
      <div v-for="o in skipped" :key="o.duty_shift_id" class="option-row skipped">
        <span class="option-text">{{ o.duty_date }} {{ o.shift_name }}</span>
        <span class="option-time">{{ o.start_time }}-{{ o.end_time }}</span>
        <span class="reason">{{ o.reason }}</span>
      </div>
    </div>

    <div class="section">
      <div class="section-title">已选班次（{{ selected.length }}）</div>
      <div v-if="!selected.length" class="hint">尚未选择班次，可点日历或上方列表</div>
      <div v-else class="chips">
        <el-tag v-for="p in selected" :key="p.duty_shift_id" size="small" closable @close="removePick(p)">
          {{ p.duty_date }} {{ p.shift_name }} {{ p.start_time }}-{{ p.end_time }}
        </el-tag>
      </div>
    </div>

    <div class="section">
      <div class="section-title">请假类型</div>
      <el-radio-group v-model="leaveType" size="small">
        <el-radio-button v-for="t in leaveTypes" :key="t" :value="t">{{ t }}</el-radio-button>
      </el-radio-group>
    </div>

    <div class="section">
      <div class="section-title">备注</div>
      <el-input v-model="remark" type="textarea" :rows="2" placeholder="备注（选填）" />
    </div>

    <el-alert type="warning" :closable="false" show-icon>
      提交后进入「等待顶班」状态，主任将为这些班次分配顶班人员。
    </el-alert>

    <template #footer>
      <el-button @click="dialogVisible = false">取消</el-button>
      <el-button type="danger" :disabled="!selected.length" :loading="submitting" @click="submit">
        提交请假
      </el-button>
    </template>
  </el-drawer>
</template>

<style scoped>
.drawer-title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.drawer-sub {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

.section {
  margin-bottom: 18px;
}

.section-title {
  font-size: 13px;
  font-weight: 600;
  color: #606266;
  margin-bottom: 8px;
}

.range-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.hint {
  font-size: 12px;
  color: #909399;
  padding: 6px 0;
}

.option-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 6px 0;
  border-bottom: 1px solid #f5f5f5;
  cursor: pointer;
}

.option-row:hover {
  background: #f5f7fa;
}

.option-row.skipped {
  color: #c0c4cc;
  cursor: not-allowed;
}

.option-row.skipped:hover {
  background: transparent;
}

.option-text {
  flex: 1;
}

.option-time {
  color: #909399;
}

.option-row.skipped .option-time,
.option-row.skipped .option-text {
  color: #c0c4cc;
}

.reason {
  color: #f56c6c;
  font-size: 11px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
```

- [ ] **Step 2: 构建**

Run:

```powershell
npm --prefix web run build
```

Expected: 成功（组件尚未被引用，`vue-tsc` 仍会检查其类型）。

- [ ] **Step 3: 提交**

```powershell
git add web/src/components/LeaveDrawer.vue
git commit -m "feat(roster): add leave drawer with range query and selection list"
```

---

## Task 4: RosterView 接入请假模式并删除旧弹窗

**Files:**
- Modify: `web/src/views/RosterView.vue`
- Delete: `web/src/components/LeaveDialog.vue`

- [ ] **Step 1: 更新 imports**

把 `LeaveDialog` 导入替换为：

```ts
import LeaveDrawer from '@/components/LeaveDrawer.vue'
```

并把类型导入改为：

```ts
import type { LeaveOption, LeavePick, PersonOut, RosterItem } from '@/api/types'
```

- [ ] **Step 2: 替换请假相关状态**

删除：

```ts
const leaveDialogVisible = ref(false)
const leavePreselect = ref<RosterItem[]>([])
const candidateMyItems = computed(() => items.value.filter(i => i.actual_person_id === myId.value))
```

替换为：

```ts
const leaveDialogVisible = ref(false)
const leaveMode = ref(false)
const leaveSelected = ref<LeavePick[]>([])
const leaveAvailable = ref<LeaveOption[]>([])
const leaveSkipped = ref<LeaveOption[]>([])
const leaveOptionsLoading = ref(false)
const leaveSubmitting = ref(false)
const leaveRangeFrom = ref('')
const leaveRangeTo = ref('')
let leaveReqSeq = 0
```

- [ ] **Step 3: 新增可见范围与请假辅助逻辑**

放在 `loadPersons` 之后：

```ts
/** 当前月日历网格的首尾日期（与 load 的拉取范围一致） */
function monthGridRange(): { from: string; to: string } {
  const first = dayjs(month.value + '-01')
  return {
    from: first.startOf('week').format('YYYY-MM-DD'),
    to: first.endOf('month').endOf('week').format('YYYY-MM-DD'),
  }
}

function toLeavePick(it: RosterItem): LeavePick {
  return {
    duty_shift_id: it.id,
    duty_date: it.duty_date,
    shift_name: it.shift_name,
    start_time: it.start_time,
    end_time: it.end_time,
  }
}

async function fetchLeaveOptions(from: string, to: string) {
  const seq = ++leaveReqSeq
  leaveOptionsLoading.value = true
  try {
    const res = await api.leaveOptions(from, to)
    if (seq !== leaveReqSeq) return
    leaveAvailable.value = res.available
    leaveSkipped.value = res.skipped
  } finally {
    if (seq === leaveReqSeq) leaveOptionsLoading.value = false
  }
}

async function openLeaveDrawer(preselect: RosterItem[] = []) {
  resetPairMode()
  leaveMode.value = true
  leaveDialogVisible.value = true
  const merged = new Map<number, LeavePick>()
  for (const p of leaveSelected.value) merged.set(p.duty_shift_id, p)
  for (const it of preselect) {
    if (it.original_person_id === myId.value) merged.set(it.id, toLeavePick(it))
  }
  leaveSelected.value = Array.from(merged.values())
  const range = monthGridRange()
  leaveRangeFrom.value = range.from
  leaveRangeTo.value = range.to
  await fetchLeaveOptions(range.from, range.to)
}

function closeLeaveDrawer() {
  leaveReqSeq++ // 作废仍在途的 options 请求
  leaveMode.value = false
  leaveSelected.value = []
  leaveAvailable.value = []
  leaveSkipped.value = []
}

watch(leaveDialogVisible, (v) => {
  if (!v) closeLeaveDrawer()
})

function toggleLeavePick(pick: LeavePick) {
  const idx = leaveSelected.value.findIndex(p => p.duty_shift_id === pick.duty_shift_id)
  if (idx >= 0) leaveSelected.value.splice(idx, 1)
  else leaveSelected.value.push(pick)
}

async function submitLeave(payload: { leaveType: string; reason: string }) {
  if (!leaveSelected.value.length || leaveSubmitting.value) return
  leaveSubmitting.value = true
  try {
    await api.createLeave({
      leave_type: payload.leaveType,
      reason: payload.reason || payload.leaveType,
      shift_ids: leaveSelected.value.map(p => p.duty_shift_id),
    })
    ElMessage.success('请假已提交，等待顶班')
    leaveDialogVisible.value = false
    await load()
  } finally {
    leaveSubmitting.value = false
  }
}
```

- [ ] **Step 4: 新增计算属性**

放在 `highlightedKeys` 之后：

```ts
/** 请假模式下日历只保留本人原值班班次（多人班次整组保留） */
const calendarItems = computed(() => {
  if (!leaveMode.value) return items.value
  return items.value.filter(i => i.original_person_id === myId.value)
})

const leaveSelectedIds = computed(() => new Set(leaveSelected.value.map(p => p.duty_shift_id)))

const leaveDisabledMap = computed(() => {
  const m = new Map<number, string>()
  if (!leaveMode.value) return m
  for (const s of leaveSkipped.value) {
    if (s.reason) m.set(s.duty_shift_id, s.reason)
  }
  return m
})
```

- [ ] **Step 5: onShiftClick 顶部增加请假分支**

在 `onShiftClick` 函数体第一行之前插入：

```ts
// --- LEAVE MODE: 点选本人班次加入/移出请假清单 ---
if (leaveMode.value) {
  const mine = payload.items.filter(i => i.original_person_id === myId.value)
  if (!mine.length) return
  const disabled = mine.filter(i => leaveDisabledMap.value.has(i.id))
  if (disabled.length) {
    ElMessage.warning(leaveDisabledMap.value.get(disabled[0].id)!)
  }
  const selectable = mine.filter(i => !leaveDisabledMap.value.has(i.id))
  if (!selectable.length) return
  const allSelected = selectable.every(i => leaveSelectedIds.value.has(i.id))
  for (const it of selectable) {
    if (allSelected) {
      toggleLeavePick(toLeavePick(it))
    } else if (!leaveSelectedIds.value.has(it.id)) {
      toggleLeavePick(toLeavePick(it))
    }
  }
  return
}
```

- [ ] **Step 6: popover 请假动作改为打开抽屉**

把 `onPopoverAction` 中：

```ts
case 'leave':
  leavePreselect.value = popoverGroup.value
  leaveDialogVisible.value = true
  break
```

替换为：

```ts
case 'leave':
  openLeaveDrawer(popoverGroup.value)
  break
```

- [ ] **Step 7: 批量换班与请假互斥**

在 `startBatchSwap` 第一行插入：

```ts
if (leaveMode.value) leaveDialogVisible.value = false
```

- [ ] **Step 8: 月份切换时同步刷新请假选项**

把原来的：

```ts
watch(month, load)
```

替换为：

```ts
watch(month, async () => {
  await load()
  if (leaveMode.value) {
    const range = monthGridRange()
    leaveRangeFrom.value = range.from
    leaveRangeTo.value = range.to
    await fetchLeaveOptions(range.from, range.to)
  }
})
```

- [ ] **Step 9: 工具栏新增请假按钮**

在 `toolbar-right` 中「批量换班」按钮之前插入：

```vue
<el-button
  v-if="auth.isOperator"
  size="small"
  type="danger"
  plain
  :disabled="pairMode !== null"
  @click="openLeaveDrawer()"
>
  📝 发起请假
</el-button>
```

- [ ] **Step 10: 日历接入过滤与请假 props**

把 `<RosterCalendar>` 的 `:items` 改为 `:items="calendarItems"`，并新增：

```vue
:leave-mode="leaveMode"
:leave-selected-ids="leaveSelectedIds"
:leave-disabled="leaveDisabledMap"
```

- [ ] **Step 11: 用 LeaveDrawer 替换 LeaveDialog**

将模板底部的：

```vue
<LeaveDialog
  v-model:visible="leaveDialogVisible"
  :preselected="leavePreselect"
  :candidate-items="candidateMyItems"
  @submitted="load"
/>
```

替换为：

```vue
<LeaveDrawer
  v-model:visible="leaveDialogVisible"
  :selected="leaveSelected"
  :available="leaveAvailable"
  :skipped="leaveSkipped"
  :loading="leaveOptionsLoading"
  :submitting="leaveSubmitting"
  :range-from="leaveRangeFrom"
  :range-to="leaveRangeTo"
  @toggle="toggleLeavePick"
  @query="fetchLeaveOptions"
  @submit="submitLeave"
/>
```

- [ ] **Step 12: 删除旧组件**

```powershell
git rm web/src/components/LeaveDialog.vue
```

确认 `RosterView.vue` 中已无 `LeaveDialog`、`leavePreselect`、`candidateMyItems` 引用：

```powershell
Select-String -Path web/src/views/RosterView.vue -Pattern "LeaveDialog|leavePreselect|candidateMyItems"
```

Expected: 无输出。

- [ ] **Step 13: 构建**

Run:

```powershell
npm --prefix web run build
```

Expected: `vue-tsc` 无报错，`vite build` 成功。

- [ ] **Step 14: 提交**

```powershell
git add web/src/views/RosterView.vue
git commit -m "feat(roster): open leave drawer from toolbar with calendar selection mode"
```

---

## Task 5: 端到端手工验收

**Files:** 无代码改动（仅验证）。

前置：本地或测试环境可用 operator / director / admin 账号各一个，且 operator 在当月有排班。

- [ ] **Step 1: 启动本地前端**

Run:

```powershell
npm --prefix web run dev
```

Expected: Vite 启动并输出本地地址；浏览器打开可登录。

- [ ] **Step 2: 角色可见性**

用 operator 登录：工具栏出现「📝 发起请假」；点自己的班次，popover 出现「请假」。
用 director / admin / maintenance 登录：工具栏无该按钮；点任意班次，popover 无「请假」项。

Expected: 与上述一致。

- [ ] **Step 3: 请假模式过滤与点选**

operator 点「📝 发起请假」：右侧抽屉打开，日历只保留自己参与的班次，同事姓名仍在多人班次中显示且本人加粗。
点一个可请班次：chip 变为橙色高亮，抽屉「已选班次」出现对应 tag；再点一次取消。

Expected: 高亮与已选 tag 同步增减。

- [ ] **Step 4: 不可请置灰**

找一个已请假（显示「假」）或已开始的本人班次：chip 半透明置灰，hover 显示原因；点击弹出 `ElMessage.warning` 原因，且不加入已选。

Expected: 不会选中。

- [ ] **Step 5: 跨月范围查询**

在抽屉里把日期范围改到下个月并点「查询」：可请/不可请列表按新范围刷新，`loading` 期间查询按钮禁用。
选择跨月的班次后切回本月：已选 tag 保留，日历高亮只对本月可见班次生效。

Expected: 已选不丢失。

- [ ] **Step 6: 互斥与关闭**

抽屉打开时点「🔄 批量换班」：抽屉关闭，进入批量换班步骤1横幅；配对中点「发起请假」按钮为禁用。
按 ESC 或点抽屉关闭：退出请假模式，日历恢复显示全部班次。

Expected: 两种模式不会同时处于激活状态。

- [ ] **Step 7: 提交与刷新**

选择 1–2 个可请班次，选请假类型、填备注，点「提交请假」。
Expected: 提示「请假已提交，等待顶班」，抽屉关闭，日历刷新；再次打开抽屉时这些班次已从「可请班次」移到「不可请班次」（原因「已存在请假」）。「我的请假」页可见新单据。
说明：排班行仅在主任安排顶班后才置为 `leave_pending`，此时日历才出现「假」角标；提交请假本身不改变角标，这是现有后端行为。

- [ ] **Step 8: 无班次空态**

切换到没有任何本人班次的月份后打开抽屉。
Expected: 显示「该范围内暂无你的班次」，提交按钮禁用。

- [ ] **Step 9: 收尾**

确认 `git status` 干净；如有验收中发现的修复，单独提交并在提交信息中说明。

```powershell
git status --short
```

Expected: 无未提交改动。
