# 独立请假页 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增 `/leaves/apply` 独立请假页：紧凑月历只显示本人原值班班次，右侧操作栏完成日期范围一键多选、已选班次、类型、备注与提交；同时移除旧请假抽屉与排班页请假模式。

**Architecture:** 页面 `LeaveApplyView.vue` 负责月份加载、选择状态与提交；`CompactLeaveCalendar.vue` 只消费 `LeaveOption[]` 渲染 6×7 紧凑网格。排班页与「我的请假」页的入口改为路由跳转，旧抽屉组件删除。后端与接口不变。

**Tech Stack:** Vue 3.5 + TypeScript + Element Plus + dayjs + vue-router；后端 FastAPI 接口 `GET /api/v1/leaves/options`、`POST /api/v1/leaves` 保持现状。

**验证说明:** 项目没有前端单元测试框架，`web/package.json` 只有 `dev/build/preview`。每个任务的自动验证为 `npm run build`（内含 `vue-tsc --noEmit`），最终任务按第 11 节做浏览器手工走查。不要为本计划引入测试框架。

**规格文档:** `docs/superpowers/specs/2026-12-09-leave-apply-page-design.md`

---

## Task 1: 新增紧凑请假日历组件

**Files:**
- Create: `web/src/components/CompactLeaveCalendar.vue`

- [ ] **Step 1: 创建组件**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { LeaveOption } from '@/api/types'

interface DayShift {
  option: LeaveOption
  reason: string | null
}

const props = defineProps<{
  month: string
  available: LeaveOption[]
  skipped: LeaveOption[]
  selectedIds: Set<number>
}>()

const emit = defineEmits<{
  (e: 'toggle', option: LeaveOption): void
  (e: 'warn', message: string): void
}>()

const monthStart = computed(() => dayjs(props.month + '-01'))

/** 6 周 × 7 天，从当月第一天所在周的周一开始 */
const weeks = computed(() => {
  const start = monthStart.value.startOf('week')
  return Array.from({ length: 6 }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})

/** 按日期聚合，可请与不可请都展示，一天多班全部保留 */
const dayMap = computed(() => {
  const map = new Map<string, DayShift[]>()
  const push = (option: LeaveOption, reason: string | null) => {
    const list = map.get(option.duty_date) ?? []
    list.push({ option, reason })
    map.set(option.duty_date, list)
  }
  for (const option of props.available) push(option, null)
  for (const option of props.skipped) push(option, option.reason ?? '不可请')
  for (const list of map.values()) {
    list.sort((a, b) => a.option.start_time.localeCompare(b.option.start_time))
  }
  return map
})

function shiftsOf(day: dayjs.Dayjs): DayShift[] {
  return dayMap.value.get(day.format('YYYY-MM-DD')) ?? []
}

function isToday(day: dayjs.Dayjs): boolean {
  return day.isSame(dayjs(), 'day')
}

function isOutside(day: dayjs.Dayjs): boolean {
  return day.month() !== monthStart.value.month()
}

function isWeekend(day: dayjs.Dayjs): boolean {
  return day.day() === 0 || day.day() === 6
}

function timeText(option: LeaveOption): string {
  const nextDay = option.end_time <= option.start_time ? '次日' : ''
  return `${option.start_time}-${nextDay}${option.end_time}`
}

function onClickShift(item: DayShift) {
  if (item.reason) emit('warn', item.reason)
  else emit('toggle', item.option)
}
</script>

<template>
  <div class="calendar">
    <div
      v-for="(w, idx) in ['一', '二', '三', '四', '五', '六', '日']"
      :key="w"
      class="weekday"
      :class="{ weekend: idx >= 5 }"
    >
      {{ w }}
    </div>

    <template v-for="(week, wi) in weeks" :key="wi">
      <div
        v-for="day in week"
        :key="day.format('YYYY-MM-DD')"
        class="cell"
        :class="{ outside: isOutside(day), today: isToday(day), weekend: isWeekend(day) }"
      >
        <div class="date-num">{{ day.date() }}</div>
        <button
          v-for="item in shiftsOf(day)"
          :key="item.option.duty_shift_id"
          type="button"
          class="shift"
          :class="{
            selected: selectedIds.has(item.option.duty_shift_id),
            disabled: !!item.reason,
          }"
          :title="item.reason ?? `${item.option.shift_name} ${timeText(item.option)}`"
          @click="onClickShift(item)"
        >
          <span v-if="selectedIds.has(item.option.duty_shift_id)" class="check">✓</span>
          <span class="shift-name">{{ item.option.shift_name }}</span>
          <span class="shift-time">{{ timeText(item.option) }}</span>
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.calendar {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}

.weekday {
  text-align: center;
  color: #909399;
  font-size: 12px;
  padding: 4px 0;
  font-weight: 500;
}

.weekday.weekend {
  color: #f56c6c;
}

.cell {
  min-height: 64px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.cell.outside {
  opacity: 0.45;
}

.cell.today {
  border-color: #409eff;
}

.date-num {
  font-size: 12px;
  color: #909399;
  font-weight: 500;
}

.cell.weekend .date-num {
  color: #f56c6c;
}

.shift {
  display: flex;
  align-items: center;
  gap: 3px;
  width: 100%;
  padding: 1px 4px;
  border: 1px solid transparent;
  border-left: 3px solid #409eff;
  border-radius: 3px;
  background: #ecf5ff;
  color: #409eff;
  font-family: inherit;
  font-size: 11px;
  line-height: 15px;
  text-align: left;
  cursor: pointer;
  overflow: hidden;
  white-space: nowrap;
}

.shift:hover {
  box-shadow: 0 1px 4px rgba(64, 158, 255, 0.25);
}

.shift.selected {
  border-color: #e6a23c;
  border-left-color: #e6a23c;
  background: #fdf6ec;
  color: #b88230;
}

.shift.disabled {
  border-color: #e4e7ed;
  border-left-color: #c0c4cc;
  border-style: dashed;
  background: #f5f7fa;
  color: #c0c4cc;
  cursor: not-allowed;
}

.shift.disabled:hover {
  box-shadow: none;
}

.check {
  flex-shrink: 0;
  font-weight: 700;
}

.shift-name {
  flex-shrink: 0;
  font-weight: 700;
}

.shift-time {
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 768px) {
  .cell {
    min-height: 56px;
    padding: 3px;
  }
  .shift {
    font-size: 10px;
    padding: 1px 3px;
  }
}

@media (max-width: 480px) {
  .shift-time {
    display: none;
  }
}
</style>
```

- [ ] **Step 2: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 命令结束且无 TypeScript 报错，输出包含 `✓ built in ...`。

- [ ] **Step 3: 提交**

```powershell
git add web/src/components/CompactLeaveCalendar.vue
git commit -m "feat(leave): add compact leave calendar component"
```

---

## Task 2: 新增独立请假页

**Files:**
- Create: `web/src/views/LeaveApplyView.vue`

- [ ] **Step 1: 创建页面**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOption, LeavePick } from '@/api/types'
import CompactLeaveCalendar from '@/components/CompactLeaveCalendar.vue'

type DateRange = [string, string]

const route = useRoute()
const router = useRouter()

const leaveTypes = ['病假', '事假', '年假', '婚假', '产假', '丧假', '其他']

function parseMonth(raw: unknown): string {
  const value = typeof raw === 'string' ? raw : ''
  const matched = /^(\d{4})-(\d{2})$/.exec(value)
  if (matched && Number(matched[2]) >= 1 && Number(matched[2]) <= 12) return value
  return dayjs().format('YYYY-MM')
}

function monthRange(value: string): DateRange {
  const first = dayjs(value + '-01')
  return [first.format('YYYY-MM-DD'), first.endOf('month').format('YYYY-MM-DD')]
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
  set: (value: string) => applyMonth(value, true),
})
const range = ref<DateRange | null>(monthRange(month.value))
const available = ref<LeaveOption[]>([])
const skipped = ref<LeaveOption[]>([])
const selected = ref<LeavePick[]>([])
const leaveType = ref('病假')
const remark = ref('')
const loading = ref(false)
const rangeLoading = ref(false)
const submitting = ref(false)

/** 路由带入的预选班次 id；非法值直接忽略 */
const preselectIds = (typeof route.query.shift === 'string' ? route.query.shift : '')
  .split(',')
  .map((value) => Number(value))
  .filter((value) => Number.isInteger(value) && value > 0)

let loadSeq = 0
let preselectApplied = false

const selectedIds = computed(() => new Set(selected.value.map((p) => p.duty_shift_id)))
const sortedSelected = computed(() =>
  [...selected.value].sort((a, b) =>
    (a.duty_date + a.start_time).localeCompare(b.duty_date + b.start_time),
  ),
)

function toPick(option: LeaveOption): LeavePick {
  return {
    duty_shift_id: option.duty_shift_id,
    duty_date: option.duty_date,
    shift_name: option.shift_name,
    start_time: option.start_time,
    end_time: option.end_time,
  }
}

async function loadMonth() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const { from, to } = gridRange(month.value)
    const res = await api.leaveOptions(from, to)
    if (seq !== loadSeq) return
    available.value = res.available
    skipped.value = res.skipped
  } catch {
    /* 错误提示由 axios 拦截器统一处理 */
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

/** resetRange 只在用户主动切月时为 true；范围一键加入触发的跳月保留用户所选区间 */
function applyMonth(next: string, resetRange: boolean) {
  const matched = /^(\d{4})-(\d{2})$/.exec(next)
  if (!matched || Number(matched[2]) < 1 || Number(matched[2]) > 12) return
  if (next === month.value) return
  month.value = next
  if (resetRange) range.value = monthRange(next)
  loadMonth()
}

function gotoMonth(dir: number) {
  applyMonth(dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM'), true)
}

function gotoToday() {
  applyMonth(dayjs().format('YYYY-MM'), true)
}

function toggleOption(option: LeaveOption) {
  const idx = selected.value.findIndex((p) => p.duty_shift_id === option.duty_shift_id)
  if (idx >= 0) selected.value.splice(idx, 1)
  else selected.value.push(toPick(option))
}

function removePick(pick: LeavePick) {
  selected.value = selected.value.filter((p) => p.duty_shift_id !== pick.duty_shift_id)
}

function clearSelected() {
  selected.value = []
}

function onWarn(message: string) {
  ElMessage.warning(message)
}

/** 首次加载完成后执行一次，避免切月重复预选 */
function applyPreselect() {
  if (preselectApplied) return
  preselectApplied = true
  if (!preselectIds.length) return
  const availableMap = new Map(available.value.map((o) => [o.duty_shift_id, o]))
  const skippedMap = new Map(skipped.value.map((o) => [o.duty_shift_id, o]))
  let skippedHit: LeaveOption | null = null
  for (const id of preselectIds) {
    if (selectedIds.value.has(id)) continue
    const option = availableMap.get(id)
    if (option) {
      selected.value.push(toPick(option))
      continue
    }
    const blocked = skippedMap.get(id)
    if (blocked) skippedHit = blocked
  }
  if (skippedHit) ElMessage.warning(`所选班次不可请假：${skippedHit.reason ?? '不可请'}`)
}

async function addRange() {
  if (!range.value || rangeLoading.value) return
  const [from, to] = range.value
  if (from > to) {
    ElMessage.warning('结束日期不能早于开始日期')
    return
  }
  rangeLoading.value = true
  try {
    const res = await api.leaveOptions(from, to)
    const existing = new Set(selected.value.map((p) => p.duty_shift_id))
    let added = 0
    for (const option of res.available) {
      if (existing.has(option.duty_shift_id)) continue
      selected.value.push(toPick(option))
      existing.add(option.duty_shift_id)
      added += 1
    }
    if (added > 0) {
      ElMessage.success(
        `已加入 ${added} 个班次${res.skipped.length ? `，${res.skipped.length} 个不可请已跳过` : ''}`,
      )
    } else if (res.skipped.length > 0) {
      ElMessage.warning(`该范围内没有可请班次（${res.skipped[0].reason ?? '不可请'}）`)
    } else {
      ElMessage.info('该范围内没有你的班次')
    }
    const fromMonth = from.slice(0, 7)
    if (fromMonth !== month.value) applyMonth(fromMonth, false)
  } finally {
    rangeLoading.value = false
  }
}

function cancel() {
  router.push({ name: 'roster' })
}

async function submit() {
  if (!selected.value.length || submitting.value) return
  submitting.value = true
  try {
    await api.createLeave({
      leave_type: leaveType.value,
      reason: remark.value.trim() || leaveType.value,
      shift_ids: selected.value.map((p) => p.duty_shift_id),
    })
    ElMessage.success('请假已提交，等待顶班')
    router.push({ name: 'roster' })
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await loadMonth()
  applyPreselect()
})
</script>

<template>
  <div class="page">
    <div class="topbar">
      <el-button text @click="cancel">← 返回排班</el-button>
      <div class="title">发起请假</div>
      <div class="month-nav">
        <el-button size="small" @click="gotoMonth(-1)">‹ 上月</el-button>
        <el-date-picker
          v-model="monthModel"
          type="month"
          value-format="YYYY-MM"
          :clearable="false"
          size="small"
          style="width: 150px"
        />
        <el-button size="small" @click="gotoMonth(1)">下月 ›</el-button>
        <el-button size="small" @click="gotoToday">回到本月</el-button>
      </div>
    </div>

    <div class="layout">
      <div class="calendar-card" v-loading="loading">
        <CompactLeaveCalendar
          :month="month"
          :available="available"
          :skipped="skipped"
          :selected-ids="selectedIds"
          @toggle="toggleOption"
          @warn="onWarn"
        />
        <div class="legend">
          <span class="legend-item"><i class="dot dot-available" />可选</span>
          <span class="legend-item"><i class="dot dot-selected" />已选</span>
          <span class="legend-item"><i class="dot dot-disabled" />不可请（悬停看原因）</span>
        </div>
      </div>

      <aside class="panel">
        <section class="section">
          <div class="section-title">日期范围</div>
          <el-date-picker
            v-model="range"
            type="daterange"
            value-format="YYYY-MM-DD"
            :clearable="false"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            size="small"
            class="range-picker"
          />
          <el-button
            class="range-btn"
            size="small"
            type="primary"
            plain
            :loading="rangeLoading"
            :disabled="!range"
            @click="addRange"
          >
            一键加入
          </el-button>
          <div class="hint">默认当前月，可跨月选择；只加入可请班次</div>
        </section>

        <section class="section">
          <div class="section-head">
            <div class="section-title">已选班次（{{ selected.length }}）</div>
            <el-button v-if="selected.length" text size="small" type="danger" @click="clearSelected">
              清空
            </el-button>
          </div>
          <div v-if="!selected.length" class="hint">尚未选择班次，可点日历或使用日期范围</div>
          <div v-else class="selected-list">
            <div v-for="p in sortedSelected" :key="p.duty_shift_id" class="selected-row">
              <span class="sel-date">{{ p.duty_date.slice(5) }}</span>
              <span class="sel-shift">{{ p.shift_name }}</span>
              <span class="sel-time">{{ p.start_time }}-{{ p.end_time }}</span>
              <el-button text size="small" @click="removePick(p)">×</el-button>
            </div>
          </div>
        </section>

        <section class="section">
          <div class="section-title">请假类型</div>
          <el-radio-group v-model="leaveType" size="small">
            <el-radio-button v-for="t in leaveTypes" :key="t" :value="t">{{ t }}</el-radio-button>
          </el-radio-group>
        </section>

        <section class="section">
          <div class="section-title">备注</div>
          <el-input v-model="remark" type="textarea" :rows="3" placeholder="备注（选填）" />
        </section>

        <el-alert type="warning" :closable="false" show-icon>
          提交后进入「等待顶班」状态，主任将为这些班次分配顶班人员。
        </el-alert>

        <div class="actions">
          <el-button @click="cancel">取消</el-button>
          <el-button type="danger" :disabled="!selected.length" :loading="submitting" @click="submit">
            提交请假
          </el-button>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.page {
  padding: 16px;
}

.topbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.month-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  flex-wrap: wrap;
}

.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 16px;
  align-items: start;
}

.calendar-card {
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 12px;
  color: #606266;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #f2f6fc;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.dot {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 3px;
}

.dot-available {
  background: #ecf5ff;
  border-left: 3px solid #409eff;
}

.dot-selected {
  background: #fdf6ec;
  border: 1px solid #e6a23c;
}

.dot-disabled {
  background: #f5f7fa;
  border: 1px dashed #c0c4cc;
}

.panel {
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 16px;
  position: sticky;
  top: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.section-title {
  font-size: 13px;
  font-weight: 600;
  color: #606266;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.range-picker {
  width: 100%;
}

.range-btn {
  width: 100%;
  margin-top: 8px;
}

.hint {
  font-size: 12px;
  color: #909399;
  line-height: 18px;
}

.hint:not(:first-child) {
  margin-top: 6px;
}

.selected-list {
  max-height: 240px;
  overflow-y: auto;
}

.selected-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 4px 0;
  border-bottom: 1px dashed #f0f0f0;
}

.sel-date {
  color: #909399;
  flex-shrink: 0;
}

.sel-shift {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sel-time {
  color: #909399;
  flex-shrink: 0;
}

.actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid #ebeef5;
}

@media (max-width: 1024px) {
  .layout {
    grid-template-columns: 1fr;
  }

  .panel {
    position: static;
  }

  .actions {
    position: sticky;
    bottom: 0;
    background: #fff;
    padding-bottom: 8px;
  }
}
</style>
```

- [ ] **Step 2: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 无 TypeScript 报错，构建成功。若 Element Plus 对 `daterange` 的 `v-model` 类型报错，将 `range` 声明改为 `ref<string[]>(monthRange(month.value))`，并把 `addRange` 中的解构改为 `const [from, to] = range.value`，不要改动交互逻辑。

- [ ] **Step 3: 提交**

```powershell
git add web/src/views/LeaveApplyView.vue
git commit -m "feat(leave): add dedicated leave apply page"
```

---

## Task 3: 注册路由并把入口改为跳转

**Files:**
- Modify: `web/src/router/index.ts`
- Modify: `web/src/views/RosterView.vue`
- Modify: `web/src/views/LeavesView.vue`

- [ ] **Step 1: 注册路由**

在 `web/src/router/index.ts` 的 `leaves` 路由下一行新增：

```ts
      { path: 'leaves/apply', name: 'leave-apply', component: () => import('@/views/LeaveApplyView.vue'), meta: { title: '发起请假', roles: ['operator'] } },
```

- [ ] **Step 2: 排班页工具栏与气泡入口改为跳转**

在 `web/src/views/RosterView.vue` 中：

1. 在 `import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'` 之后新增：

```ts
import { useRouter } from 'vue-router'
```

2. 在 `const myId = computed(() => auth.user?.id ?? 0)` 之后新增：

```ts
const router = useRouter()
```

3. 在 `function gotoToday() { month.value = dayjs().format('YYYY-MM') }` 之后新增：

```ts
/** 跳转独立请假页；气泡入口额外带本人原值班班次作为预选 */
function goLeaveApply(preselect: RosterItem[] = []) {
  const ids = preselect
    .filter((it) => it.original_person_id === myId.value)
    .map((it) => it.id)
  router.push({
    name: 'leave-apply',
    query: ids.length
      ? { month: month.value, shift: ids.join(',') }
      : { month: month.value },
  })
}
```

4. 工具栏按钮：

```html
        <el-button
          v-if="auth.isOperator"
          size="small"
          type="danger"
          plain
          :disabled="pairMode !== null"
          @click="openLeaveDrawer()"
        >
```

改为：

```html
        <el-button
          v-if="auth.isOperator"
          size="small"
          type="danger"
          plain
          :disabled="pairMode !== null"
          @click="goLeaveApply()"
        >
```

5. `onPopoverAction` 中：

```ts
    case 'leave':
      openLeaveDrawer(popoverGroup.value)
      break
```

改为：

```ts
    case 'leave':
      goLeaveApply(popoverGroup.value)
      break
```

- [ ] **Step 3: 「我的请假」页入口改为跳转**

在 `web/src/views/LeavesView.vue` 中：

1. 在 `import { onMounted, ref, watch } from 'vue'` 之后新增：

```ts
import { useRouter } from 'vue-router'
```

2. 在 `const auth = useAuthStore()` 之后新增：

```ts
const router = useRouter()
```

3. 在 `const statusLabel` 定义之前新增：

```ts
function goLeaveApply() {
  router.push({ name: 'leave-apply', query: { month: dayjs().format('YYYY-MM') } })
}
```

4. 模板按钮：

```html
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="openDialog">发起请假</el-button>
```

改为：

```html
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="goLeaveApply">发起请假</el-button>
```

- [ ] **Step 4: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 构建成功；此时旧的 `LeaveDrawer` 仍存在但已无入口。

- [ ] **Step 5: 提交**

```powershell
git add web/src/router/index.ts web/src/views/RosterView.vue web/src/views/LeavesView.vue
git commit -m "feat(leave): route leave entries to apply page"
```

---

## Task 4: 清理排班页请假模式

**Files:**
- Modify: `web/src/views/RosterView.vue`

- [ ] **Step 1: 清理导入与请假状态**

1. 将导入块：

```ts
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOption, LeavePick, PersonOut, RosterItem } from '@/api/types'
import LeaveDrawer from '@/components/LeaveDrawer.vue'
import RosterCalendar from '@/components/RosterCalendar.vue'
```

改为：

```ts
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import RosterCalendar from '@/components/RosterCalendar.vue'
```

2. 删除请假状态块：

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

- [ ] **Step 2: 删除请假计算属性**

删除：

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

- [ ] **Step 3: 删除请假数据与提交函数**

删除从 `/** 当前月日历网格的首尾日期（与 load 的拉取范围一致） */` 开始，到 `submitLeave` 函数结束的整段（包含 `monthGridRange`、`toLeavePick`、`fetchLeaveOptions`、`openLeaveDrawer`、`closeLeaveDrawer`、`watch(leaveDialogVisible, ...)`、`toggleLeavePick`、`submitLeave`）。

删除后，`loadPersons()` 应直接接 `// ============== MONTH NAV ==============`。

- [ ] **Step 4: 删除点击分支与互斥逻辑**

1. 删除 `onShiftClick` 开头的请假分支：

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

2. 在 `startBatchSwap` 中删除：

```ts
  if (leaveMode.value) leaveDialogVisible.value = false
```

3. 月份监听：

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

改为：

```ts
watch(month, async () => {
  await load()
})
```

- [ ] **Step 5: 更新日历 props 并移除抽屉模板**

1. 日历：

```html
      <RosterCalendar
        :month="month"
        :items="calendarItems"
        :my-id="myId"
        :highlighted-keys="highlightedKeys"
        :leave-mode="leaveMode"
        :leave-selected-ids="leaveSelectedIds"
        :leave-disabled="leaveDisabledMap"
        @shift-click="onShiftClick"
      />
```

改为：

```html
      <RosterCalendar
        :month="month"
        :items="items"
        :my-id="myId"
        :highlighted-keys="highlightedKeys"
        @shift-click="onShiftClick"
      />
```

2. 删除模板中的整个 `LeaveDrawer` 块（从 `<LeaveDrawer` 到 `/>`，位于 `SwapConfirmDialog` 之后、`SubstituteDialog` 之前）。

- [ ] **Step 6: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 构建成功，无未定义标识符；`RosterView.vue` 不再引用请假状态。

- [ ] **Step 7: 提交**

```powershell
git add web/src/views/RosterView.vue
git commit -m "refactor(roster): remove inline leave mode"
```

---

## Task 5: 移除日历组件的请假 props

**Files:**
- Modify: `web/src/components/RosterCalendar.vue`
- Modify: `web/src/components/RosterCell.vue`

- [ ] **Step 1: 精简 `RosterCalendar.vue`**

将 props：

```ts
const props = withDefaults(defineProps<{
  month: string            // 'YYYY-MM' format
  items: RosterItem[]      // ALL items for the visible 6-week window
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

改为：

```ts
const props = defineProps<{
  month: string            // 'YYYY-MM' format
  items: RosterItem[]      // ALL items for the visible 6-week window
  myId: number
  highlightedKeys: Set<string>
}>()
```

删除模板中的三行透传：

```html
        :leave-mode="leaveMode"
        :leave-selected-ids="leaveSelectedIds"
        :leave-disabled="leaveDisabled"
```

- [ ] **Step 2: 精简 `RosterCell.vue` 的 props 与逻辑**

将 props：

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

改为：

```ts
const props = defineProps<{
  day: dayjs.Dayjs
  items: RosterItem[]
  myId: number
  monthStart: dayjs.Dayjs
  highlightedKeys: Set<string>
}>()
```

删除以下函数（整段）：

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
```

将 `chipTitle` 改为：

```ts
/** chip 的 tooltip：班次名 + 时间 */
function chipTitle(group: RosterItem[]): string {
  const time = `${group[0].shift_name} ${group[0].start_time}-${group[0].end_time <= group[0].start_time ? '次日' : ''}${group[0].end_time}`
  return time
}
```

模板中删除：

```html
           'leave-selected': isLeaveSelected(group),
           'leave-disabled': !!leaveDisabledReason(group),
```

样式里删除：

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

- [ ] **Step 3: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 构建成功，日历组件不再出现请假相关标识符。

- [ ] **Step 4: 提交**

```powershell
git add web/src/components/RosterCalendar.vue web/src/components/RosterCell.vue
git commit -m "refactor(roster): drop leave props from calendar cells"
```

---

## Task 6: 清理「我的请假」页并删除旧抽屉

**Files:**
- Modify: `web/src/views/LeavesView.vue`
- Delete: `web/src/components/LeaveDrawer.vue`

- [ ] **Step 1: 清理 `LeavesView.vue`**

将导入与状态：

```ts
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOption, LeaveOut, LeavePick } from '@/api/types'
import LeaveDrawer from '@/components/LeaveDrawer.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const dialogVisible = ref(false)
const loading = ref(false)

const leaveSelected = ref<LeavePick[]>([])
const leaveAvailable = ref<LeaveOption[]>([])
const leaveSkipped = ref<LeaveOption[]>([])
const leaveOptionsLoading = ref(false)
const leaveSubmitting = ref(false)
const leaveRangeFrom = ref('')
const leaveRangeTo = ref('')
let leaveReqSeq = 0
```

改为：

```ts
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)
```

删除以下整段（`fetchLeaveOptions`、`openDialog`、`watch(dialogVisible, ...)`、`toggleLeavePick`、`submitLeave`）：

```ts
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

async function openDialog() {
  leaveRangeFrom.value = dayjs().format('YYYY-MM-DD')
  leaveRangeTo.value = dayjs().add(90, 'day').format('YYYY-MM-DD')
  dialogVisible.value = true
  await fetchLeaveOptions(leaveRangeFrom.value, leaveRangeTo.value)
}

watch(dialogVisible, (v) => {
  if (!v) {
    leaveReqSeq++
    leaveSelected.value = []
    leaveAvailable.value = []
    leaveSkipped.value = []
  }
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
    dialogVisible.value = false
    leaveSelected.value = []
    await load()
  } finally {
    leaveSubmitting.value = false
  }
}
```

删除模板末尾的 `LeaveDrawer` 块：

```html
    <LeaveDrawer
      v-model:visible="dialogVisible"
      :selected="leaveSelected"
      :available="leaveAvailable"
      :skipped="leaveSkipped"
      :loading="leaveOptionsLoading"
      :submitting="leaveSubmitting"
      :range-from="leaveRangeFrom"
      :range-to="leaveRangeTo"
      @toggle="toggleLeavePick"
      @query="(range) => fetchLeaveOptions(range.from, range.to)"
      @submit="submitLeave"
    />
```

- [ ] **Step 2: 删除旧抽屉组件**

```powershell
git rm web/src/components/LeaveDrawer.vue
```

- [ ] **Step 3: 类型检查与构建**

Run:

```powershell
cd web
npm run build
```

Expected: 构建成功；`LeaveDrawer.vue` 无引用。

- [ ] **Step 4: 提交**

```powershell
git add web/src/views/LeavesView.vue
git commit -m "refactor(leaves): remove legacy leave drawer"
```

---

## Task 7: 最终验证

**Files:**
- 无新增改动；仅验证。

- [ ] **Step 1: 全量构建**

Run:

```powershell
cd web
npm run build
```

Expected: `vue-tsc` 无错误，Vite 构建成功。

- [ ] **Step 2: 检查残留引用**

用 Grep 工具搜索：

- pattern: `LeaveDrawer|leaveMode|leaveSelectedIds|leaveDisabled`
- path: `web/src`
- output_mode: `content`

Expected: 无匹配结果。

- [ ] **Step 3: 手工走查**

启动后端与前端（参考 `README.md` 本地开发）：

```powershell
cd backend
uvicorn app.main:app --reload

cd web
npm run dev
```

用 operator 账号依次验证：

1. 排班页工具栏「发起请假」进入请假页，月份与排班页一致。
2. 在排班页点本人班次 → 气泡「请假」→ 请假页月份一致，该班次已预选。
3. 请假页日历只显示本人原值班班次；找一天有多个本人班次，确认全部显示且可分别选中/取消。
4. 点击灰显班次，出现后端原因提示且不选中；悬停可看到原因。
5. 选一个跨月日期范围点「一键加入」，确认已选追加、提示加入/跳过数量、日历跳到起始月且范围未被重置。
6. 单条移除、清空、切换类型、填写备注。
7. 提交成功返回排班页并提示；再次进入请假页，已提交班次应显示为不可请。
8. 直接访问 `/leaves/apply` 默认当前月；带非法 `month`/`shift` 不报错。
9. 浏览器缩到 1024px 以下，确认单列布局、按钮吸底、无横向滚动。

- [ ] **Step 4: 收尾**

若走查发现问题，按问题修复后重新执行 Step 1–3，并提交对应修复：

```powershell
git add -A
git commit -m "fix(leave): address apply page review findings"
```

若无需修复，不产生提交。
