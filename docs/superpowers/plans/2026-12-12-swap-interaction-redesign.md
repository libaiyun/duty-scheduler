# 换班交互重做（独立「发起换班」页）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增 `/swaps/apply` 独立换班页，统一单对单与批量换班：左配对面板（①选我的 → ②选对方 → ③确认）+ 右日历，支持跨月、逐对可编辑；同时移除排班页内联配对状态机与 `SwapConfirmDialog`。

**Architecture:** `SwapApplyView.vue` 负责月份加载、三步配对状态与提交；`SwapCalendar.vue` 消费 `RosterItem[]` 渲染 6×7 网格并支持多状态高亮（我的/对方/已选/不可选）+ 单条点选。排班页入口改为路由跳转，旧 `pairMode` 状态机与确认弹窗删除。后端与接口不变。

**Tech Stack:** Vue 3 + TypeScript + Element Plus + dayjs + vue-router；后端 `POST /api/v1/swaps` 保持现状。

**验证说明:** 项目没有前端单元测试框架，`web/package.json` 只有 `dev/build/preview`。每个任务的自动验证为 `cd web && npm run build`（内含 `vue-tsc --noEmit`），最终任务按规格 §11 做浏览器手工走查。不要为本计划引入测试框架。

**规格文档:** `docs/superpowers/specs/2026-12-12-swap-interaction-redesign-design.md`

---

## Task 1: 新增 SwapCalendar 组件

**Files:**
- Create: `web/src/components/SwapCalendar.vue`

- [ ] **Step 1: 创建组件**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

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

const emit = defineEmits<{
  (e: 'select', item: RosterItem): void
}>()

const monthStart = computed(() => dayjs(props.month + '-01'))

/** 6 周 × 7 天，从当月第一天所在周的周一开始 */
const weeks = computed(() => {
  const start = monthStart.value.startOf('week')
  return Array.from({ length: 6 }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})

/** 当天全部班次（每人一条，独立点选），按开始时间排序 */
function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items
    .filter((i) => i.duty_date === key)
    .sort((a, b) => a.start_time.localeCompare(b.start_time) || a.shift_def_id - b.shift_def_id)
}

function isToday(day: dayjs.Dayjs): boolean {
  return day.isSame(dayjs(), 'day')
}
function isOutside(day: dayjs.Dayjs): boolean {
  return day.month() !== monthStart.value.month()
}
function isWeekend(day: dayjs.Dayjs): boolean {
  const d = day.day()
  return d === 0 || d === 6
}

function chipClass(item: RosterItem): string {
  if (props.disabledIds.has(item.id)) return 'disabled'
  if (props.mineIds.has(item.id)) return 'mine'
  if (props.theirIds.has(item.id)) return 'theirs'
  return ''
}

function chipTitle(item: RosterItem): string {
  const next = item.end_time <= item.start_time ? '次日' : ''
  return `${item.person_name} · ${item.shift_name} ${item.start_time}-${next}${item.end_time}`
}

function timeText(item: RosterItem): string {
  const next = item.end_time <= item.start_time ? '次日' : ''
  return `${item.start_time}-${next}${item.end_time}`
}

/** 当前步骤下该班次是否为预期可点对象（仅用于视觉提示，真正校验在父组件） */
function isExpected(item: RosterItem): boolean {
  if (props.step === 'mine') return item.original_person_id === props.myId
  if (props.step === 'theirs' && props.targetId !== null) return item.original_person_id === props.targetId
  return false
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
        <div class="date-row">
          <span class="date-num">{{ day.date() }}</span>
          <span v-if="isToday(day)" class="today-badge">今天</span>
        </div>
        <button
          v-for="item in itemsOf(day)"
          :key="item.id"
          type="button"
          class="chip"
          :class="[chipClass(item), { expected: isExpected(item), dim: !isExpected(item) && chipClass(item) === '' }]"
          :title="chipTitle(item)"
          @click="emit('select', item)"
        >
          <span class="shift-name">{{ item.shift_name }}</span>
          <span class="person" :class="{ me: item.original_person_id === myId }">{{ item.person_name }}</span>
          <span class="time">{{ timeText(item) }}</span>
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
.weekday.weekend { color: #f56c6c; }
.cell {
  min-height: 84px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.cell.outside { opacity: 0.45; }
.cell.today { border-color: #409eff; }
.date-row { display: flex; align-items: center; gap: 4px; margin-bottom: 2px; }
.date-num { font-size: 12px; color: #909399; font-weight: 500; }
.cell.weekend .date-num { color: #f56c6c; }
.today-badge { font-size: 10px; color: #fff; background: #409eff; padding: 0 4px; border-radius: 3px; line-height: 14px; }
.chip {
  display: flex;
  align-items: center;
  gap: 4px;
  width: 100%;
  padding: 2px 5px;
  border: 1px solid #e4e7ed;
  border-left: 3px solid #409eff;
  border-radius: 3px;
  background: #ecf5ff;
  color: #409eff;
  font-family: inherit;
  font-size: 11px;
  line-height: 16px;
  text-align: left;
  cursor: pointer;
  overflow: hidden;
  white-space: nowrap;
}
.chip:hover { box-shadow: 0 1px 4px rgba(64, 158, 255, 0.25); }
.chip .shift-name { font-weight: 700; flex-shrink: 0; }
.chip .person { flex-shrink: 0; }
.chip .person.me { font-weight: 700; }
.chip .time { overflow: hidden; text-overflow: ellipsis; opacity: 0.8; }
.chip.expected { outline: 1.5px dashed #409eff; outline-offset: 1px; }
.chip.dim { opacity: 0.55; }
.chip.mine { border-color: #93c5fd; border-left-color: #3b82f6; background: #dbeafe; color: #1e40af; }
.chip.theirs { border-color: #86efac; border-left-color: #22c55e; background: #dcfce7; color: #166534; }
.chip.disabled {
  border-color: #e4e7ed;
  border-left-color: #c0c4cc;
  border-style: dashed;
  background: #f5f7fa;
  color: #c0c4cc;
  cursor: not-allowed;
}
.chip.disabled:hover { box-shadow: none; }
@media (max-width: 768px) {
  .cell { min-height: 60px; padding: 3px; }
  .chip { font-size: 10px; padding: 1px 3px; }
  .chip .time { display: none; }
}
</style>
```

- [ ] **Step 2: 构建验证**

Run: `cd web && npm run build`
Expected: 构建通过（新组件暂未被引用，不影响）。

---

## Task 2: 新增 SwapApplyView 页面

**Files:**
- Create: `web/src/views/SwapApplyView.vue`

- [ ] **Step 1: 创建页面（脚本 + 模板 + 样式）**

```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import SwapCalendar from '@/components/SwapCalendar.vue'
import { useAuthStore } from '@/stores/auth'

type Step = 'mine' | 'theirs' | 'confirm'
interface Pair { mine: RosterItem; their: RosterItem }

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
const targetId = ref<number | null>(null)
const pairs = ref<Pair[]>([])
const persons = ref<{ id: number; name: string }[]>([])
const loading = ref(false)
const submitting = ref(false)

const preselectIds = (typeof route.query.shift === 'string' ? route.query.shift : '')
  .split(',')
  .map((v) => Number(v))
  .filter((n) => Number.isInteger(n) && n > 0)
let loadSeq = 0
let preselectApplied = false

// ============== 班次可用性（前端置灰，后端兜底） ==============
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

// ============== 派生数据 ==============
const mineIds = computed(() => new Set(mine.value.map((m) => m.id)))
const theirIds = computed(() => new Set(pairs.value.map((p) => p.their.id)))
const matchedMineIds = computed(() => new Set(pairs.value.map((p) => p.mine.id)))
const unmatchedMine = computed(() => mine.value.filter((m) => !matchedMineIds.value.has(m.id)))
const mineSorted = computed(() =>
  [...mine.value].sort((a, b) => (a.duty_date + a.start_time).localeCompare(b.duty_date + b.start_time)),
)
const disabledIds = computed(() => {
  const s = new Set<number>()
  for (const it of items.value) if (!isAvailable(it)) s.add(it.id)
  return s
})
const allPaired = computed(
  () => mine.value.length > 0 && unmatchedMine.value.length === 0 && targetId.value !== null,
)
const targetName = computed(
  () =>
    persons.value.find((p) => p.id === targetId.value)?.name
    ?? pairs.value[0]?.their.person_name
    ?? '',
)
const activeStep = computed(() => (step.value === 'mine' ? 0 : step.value === 'theirs' ? 1 : 2))

function pairOfMine(mineId: number): Pair | undefined {
  return pairs.value.find((p) => p.mine.id === mineId)
}

// ============== 数据加载 ==============
async function loadPersons() {
  try {
    const list: PersonOut[] = await api.persons()
    persons.value = list
      .filter((p) => p.status === 'active' && p.id !== myId.value)
      .map((p) => ({ id: p.id, name: p.name }))
  } catch { /* ignore */ }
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
  if (step.value === 'confirm') return
  if (!isAvailable(item)) {
    ElMessage.warning(disableReason(item))
    return
  }
  if (step.value === 'mine') {
    if (item.original_person_id !== myId.value) {
      ElMessage.warning('步骤①只能选择自己的班次')
      return
    }
    const idx = mine.value.findIndex((m) => m.id === item.id)
    if (idx >= 0) mine.value.splice(idx, 1)
    else mine.value.push(item)
    return
  }
  // step === 'theirs'
  if (item.original_person_id === myId.value) {
    ElMessage.warning('不能选择自己的班次作为对方')
    return
  }
  if (targetId.value === null) {
    targetId.value = item.original_person_id
  } else if (item.original_person_id !== targetId.value) {
    ElMessage.warning(`对方人已锁定为 ${targetName.value}，只能选择其班次`)
    return
  }
  const exist = pairs.value.findIndex((p) => p.their.id === item.id)
  if (exist >= 0) {
    pairs.value.splice(exist, 1)
    if (pairs.value.length === 0) targetId.value = null
    return
  }
  const next = unmatchedMine.value[0]
  if (!next) {
    ElMessage.warning('已全部配对，如需调整请先移除或改配')
    return
  }
  pairs.value.push({ mine: next, their: item })
}

// ============== 配对编辑 ==============
function removeMine(m: RosterItem) {
  const idx = mine.value.findIndex((x) => x.id === m.id)
  if (idx >= 0) mine.value.splice(idx, 1)
  pairs.value = pairs.value.filter((p) => p.mine.id !== m.id)
  if (pairs.value.length === 0) targetId.value = null
}
function removePair(p: Pair) {
  pairs.value = pairs.value.filter((x) => x.their.id !== p.their.id)
  if (pairs.value.length === 0) targetId.value = null
}
function clearAll() {
  mine.value = []
  pairs.value = []
  targetId.value = null
  step.value = 'mine'
}

/** 改配：把某对方班次改配给另一个我的班次（已被占用则互换） */
function reassign(theirId: number, newMineId: number) {
  const idx = pairs.value.findIndex((p) => p.their.id === theirId)
  if (idx < 0) return
  const cur = pairs.value[idx]
  if (cur.mine.id === newMineId) return
  const other = pairs.value.find((p) => p.mine.id === newMineId)
  if (other) {
    const tmp = other.mine
    other.mine = cur.mine
    cur.mine = tmp
  } else {
    const nm = mine.value.find((m) => m.id === newMineId)
    if (nm) cur.mine = nm
  }
}

function onTargetChange(val: number | null) {
  if (val === targetId.value) return
  if (pairs.value.length > 0) {
    ElMessageBox.confirm('切换对方人将清空已配对的对方班次，是否继续？', '提示', {
      type: 'warning',
    })
      .then(() => {
        pairs.value = []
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
  if (s === 'confirm' && !allPaired.value) {
    ElMessage.warning('请将所有班次配对完成')
    return
  }
  step.value = s
}

async function onSubmit() {
  if (!allPaired.value || targetId.value === null) return
  submitting.value = true
  try {
    await api.createSwap(
      targetId.value,
      pairs.value.map((p) => ({
        initiator_shift_id: p.mine.id,
        target_shift_id: p.their.id,
      })),
    )
    ElMessage.success('换班申请已提交，等待对方确认')
    goBack()
  } catch {
    /* 错误由拦截器提示，保留已选 */
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  loadPersons()
  loadMonth()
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
      <!-- 左：配对面板 -->
      <div class="panel">
        <div v-if="step === 'mine'" class="hint">点日历上你自己的班次，可多选（再点一次取消）</div>

        <div v-else class="target-row">
          <span class="target-label">对方人：</span>
          <el-select
            :model-value="targetId"
            placeholder="选择对方人"
            clearable
            size="small"
            style="width: 170px"
            @update:model-value="(v) => onTargetChange(v as number | null)"
          >
            <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
          <span class="target-tip">（一次只能对一人）</span>
        </div>

        <div class="pair-list">
          <div v-if="mineSorted.length === 0" class="empty">尚未选择班次</div>
          <div v-for="m in mineSorted" :key="m.id" class="pair-row">
            <el-select
              v-if="step !== 'mine'"
              :model-value="m.id"
              size="small"
              class="mine-sel"
              :disabled="step !== 'theirs'"
              @update:model-value="(v) => { const p = pairOfMine(m.id); if (p) reassign(p.their.id, v as number) }"
            >
              <el-option v-for="mm in mine" :key="mm.id" :label="`我·${label(mm)}`" :value="mm.id" />
            </el-select>
            <span v-else class="mine-label">我·{{ label(m) }}</span>

            <span class="arrow">⇄</span>

            <template v-if="pairOfMine(m.id)">
              <span class="their-label">{{ pairOfMine(m.id)!.their.person_name }}·{{ label(pairOfMine(m.id)!.their) }}</span>
              <el-button
                v-if="step !== 'confirm'"
                text
                size="small"
                class="x"
                @click="removePair(pairOfMine(m.id)!)"
              >×</el-button>
            </template>
            <span v-else class="pending">待配对</span>

            <el-button v-if="step === 'mine'" text size="small" class="x" @click="removeMine(m)">×</el-button>
          </div>
        </div>

        <div class="panel-foot">
          <span class="count">
            <template v-if="step === 'mine'">已选 {{ mine.length }} 个</template>
            <template v-else>已配对 {{ pairs.length }} / {{ mine.length }}</template>
          </span>
          <div class="foot-actions">
            <el-button v-if="mine.length > 0" text size="small" @click="clearAll">清空</el-button>
            <template v-if="step === 'mine'">
              <el-button type="primary" size="small" :disabled="mine.length === 0" @click="goStep('theirs')">下一步 →</el-button>
            </template>
            <template v-else-if="step === 'theirs'">
              <el-button size="small" @click="goStep('mine')">上一步</el-button>
              <el-button type="primary" size="small" :disabled="!allPaired" @click="goStep('confirm')">下一步 →</el-button>
            </template>
            <template v-else>
              <el-button size="small" @click="goStep('theirs')">上一步</el-button>
              <el-button type="primary" size="small" :loading="submitting" @click="onSubmit">提交换班</el-button>
            </template>
          </div>
        </div>
      </div>

      <!-- 右：日历 -->
      <div class="cal-wrap">
        <SwapCalendar
          :month="month"
          :items="items"
          :my-id="myId"
          :mine-ids="mineIds"
          :their-ids="theirIds"
          :disabled-ids="disabledIds"
          :target-id="targetId"
          :step="step"
          @select="onCalendarSelect"
        />
        <div class="legend">
          <span><i class="dot mine-dot"></i>我的（已选）</span>
          <span><i class="dot theirs-dot"></i>对方（已配）</span>
          <span><i class="dot dim-dot"></i>当前步骤不可选</span>
          <span><i class="dot dis-dot"></i>不可换（悬停看原因）</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page { padding: 16px; min-height: 100%; }
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.topbar-left { display: flex; align-items: center; gap: 10px; }
.title { font-size: 16px; font-weight: 700; color: #303133; }
.stepper { flex: 1; max-width: 460px; }
.topbar-right { display: flex; align-items: center; gap: 6px; }
.body { display: flex; gap: 12px; align-items: flex-start; }
.panel {
  flex: 0 0 300px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 48px);
}
.hint { font-size: 12px; color: #606266; background: #ecf5ff; border: 1px solid #d9ecff; border-radius: 4px; padding: 6px 8px; }
.target-row { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.target-label { color: #606266; }
.target-tip { font-size: 11px; color: #909399; }
.pair-list { display: flex; flex-direction: column; gap: 5px; overflow-y: auto; flex: 1; }
.empty { font-size: 12px; color: #c0c4cc; text-align: center; padding: 16px 0; }
.pair-row {
  display: flex;
  align-items: center;
  gap: 6px;
  background: #fafbfc;
  border: 1px solid #ebeef5;
  border-radius: 5px;
  padding: 5px 7px;
  font-size: 12px;
}
.mine-sel { width: 120px; }
.mine-label { font-weight: 600; color: #1e40af; }
.arrow { color: #909399; }
.their-label { color: #166534; font-weight: 600; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pending { color: #c0c4cc; font-size: 11px; }
.x { color: #f56c6c; padding: 0 4px; }
.panel-foot { display: flex; align-items: center; justify-content: space-between; border-top: 1px solid #ebeef5; padding-top: 8px; }
.count { font-size: 12px; color: #606266; }
.foot-actions { display: flex; align-items: center; gap: 6px; }
.cal-wrap { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.legend { display: flex; gap: 16px; font-size: 11px; color: #606266; flex-wrap: wrap; }
.legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 2px; vertical-align: middle; margin-right: 4px; }
.mine-dot { background: #dbeafe; border: 1px solid #93c5fd; }
.theirs-dot { background: #dcfce7; border: 1px solid #86efac; }
.dim-dot { background: #f5f7fa; border: 1px solid #e4e7ed; opacity: 0.55; }
.dis-dot { background: #f5f7fa; border: 1px dashed #c0c4cc; }
@media (max-width: 1024px) {
  .body { flex-direction: column; }
  .panel { flex: none; width: 100%; position: static; max-height: none; }
  .cal-wrap { width: 100%; }
}
</style>
```

- [ ] **Step 2: 构建验证**

Run: `cd web && npm run build`
Expected: 构建通过（页面暂未挂路由，不影响现有功能）。

---

## Task 3: 注册路由

**Files:**
- Modify: `web/src/router/index.ts`

- [ ] **Step 1: 在 AppLayout 子路由中新增 swap-apply 路由**

在 `leaves/apply` 路由之后插入：

```ts
      { path: 'leaves/apply', name: 'leave-apply', component: () => import('@/views/LeaveApplyView.vue'), meta: { title: '发起请假', roles: ['operator'] } },
      { path: 'swaps/apply', name: 'swap-apply', component: () => import('@/views/SwapApplyView.vue'), meta: { title: '发起换班', roles: ['operator', 'maintenance', 'director'] } },
```

- [ ] **Step 2: 构建验证**

Run: `cd web && npm run build`
Expected: 构建通过；直接访问 `/swaps/apply` 可打开新页（默认当前月，步骤①）。

---

## Task 4: RosterView 接入新入口

**Files:**
- Modify: `web/src/views/RosterView.vue`

- [ ] **Step 1: 新增 goSwapApply（紧邻 goLeaveApply）**

在 `goLeaveApply` 函数之后插入：

```ts
/** 跳转独立换班页；气泡入口额外带本人原值班班次作为预选 */
function goSwapApply(preselect: RosterItem[] = []) {
  const ids = preselect
    .filter((it) => it.original_person_id === myId.value)
    .map((it) => it.id)
  router.push({
    name: 'swap-apply',
    query: ids.length
      ? { month: month.value, shift: ids.join(',') }
      : { month: month.value },
  })
}
```

- [ ] **Step 2: 工具栏「批量换班」按钮改为「发起换班」并跳转**

将模板中：

```html
        <el-button size="small" type="primary" plain :disabled="pairMode !== null" @click="startBatchSwap">
          🔄 批量换班
        </el-button>
```

替换为：

```html
        <el-button size="small" type="primary" plain @click="goSwapApply()">
          🔄 发起换班
        </el-button>
```

- [ ] **Step 3: 气泡「发起换班」动作改为跳转**

将 `onPopoverAction` 的 `case 'swap'` 分支：

```ts
    case 'swap':
      pairMode.value = 'swap'
      swapA.value = first
      ElMessage.info('已选 A 班次，请点 B 班次完成配对')
      break
```

替换为：

```ts
    case 'swap':
      goSwapApply(popoverGroup.value)
      break
```

> 注：`onPopoverAction` 顶部的 `const first = popoverGroup.value[0]` 仅被原 `case 'swap'` 使用；移除该分支后 `first` 变为未使用，**本步同步删除该行**，否则 `vue-tsc --noEmit`（开启 `noUnusedLocals`）会报错。

- [ ] **Step 4: 构建验证**

Run: `cd web && npm run build`
Expected: 构建通过；工具栏「发起换班」与气泡入口均可跳转到新页，气泡入口带预选。

---

## Task 5: 清理 RosterView 旧 pairMode 状态机 + 删除 SwapConfirmDialog

**Files:**
- Modify: `web/src/views/RosterView.vue`
- Delete: `web/src/components/SwapConfirmDialog.vue`

- [ ] **Step 1: 删除 SwapConfirmDialog 的 import**

移除：

```ts
import SwapConfirmDialog from '@/components/SwapConfirmDialog.vue'
```

- [ ] **Step 2: 删除 pair mode 状态机相关声明**

移除以下整块（脚本中 `// ============== PAIR MODE STATE MACHINE ==============` 节）：

```ts
// ============== PAIR MODE STATE MACHINE ==============
type PairMode = null | 'swap' | 'swap-batch'
const pairMode = ref<PairMode>(null)
const swapA = ref<RosterItem | null>(null)          // 单对单 A
const swapBatchMine = ref<RosterItem[]>([])         // 批量第一步收集
const swapBatchTheirs = ref<RosterItem[]>([])       // 批量第二步收集
const batchStep = ref<'mine' | 'theirs'>('mine')    // 批量当前步
```

- [ ] **Step 3: 删除 swap 弹窗状态**

移除：

```ts
// ============== DIALOGS ==============
const swapDialogVisible = ref(false)
const swapPairs = ref<{ a: RosterItem; b: RosterItem }[]>([])
```

> 保留 `subDialogVisible` / `subGroup` / `persons` 等代班相关声明。

- [ ] **Step 4: 简化 ESC 处理器**

将：

```ts
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    popoverVisible.value = false
    if (pairMode.value) {
      resetPairMode()
      ElMessage.info('已取消配对')
    }
  }
}
```

替换为：

```ts
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    popoverVisible.value = false
  }
}
```

- [ ] **Step 5: 删除 highlightedKeys 与 pairModeBanner 计算属性**

移除 `// ============== HIGHLIGHT KEYS ==============` 与 `// ============== PAIR MODE BANNER ==============` 两个 computed（`highlightedKeys` 与 `pairModeBanner`）。

> `conflictDays` / `conflictCount` 计算属性保留。

- [ ] **Step 6: 删除 resetPairMode / startBatchSwap / finishBatchMine / cancelPairMode / onSwapConfirm 函数**

移除这 5 个函数定义，以及 `onShiftClick` 中的两个 `pairMode` 分支（`// --- PAIR MODE: 单对单 swap 第二步 ---` 与 `// --- PAIR MODE: 批量 swap ---` 两段，保留其后的 `// --- DEFAULT: show popover ---` 默认分支）。

> 同步删除 `onPopoverAction` 中已无用的 `const first = popoverGroup.value[0]`（Task 4 已移除其唯一引用）。`ShiftPopover.vue` 内部的 `first` computed（`const first = computed(() => props.items[0])`）仍被其模板用于展示，**不要动它**。

- [ ] **Step 7: 模板中移除 pair banner 与 SwapConfirmDialog，去掉 pairMode 禁用**

1. 移除整个 `<!-- ====== PAIR MODE BANNER ====== -->` 的 `el-alert` 块。
2. 移除 `<!-- ====== DIALOGS ====== -->` 下的 `<SwapConfirmDialog ... />` 块（保留 `<SubstituteDialog ... />`）。
3. `RosterCalendar` 的 `:highlighted-keys="highlightedKeys"` 绑定改为 `:highlighted-keys="new Set()"`（或把 `RosterCalendar` 的该 prop 改为可选——优先用空 Set，改动最小）。
4. 工具栏「‹ 上月」「下月 ›」上的 `:disabled="pairMode !== null"` 移除。

- [ ] **Step 8: 删除 SwapConfirmDialog.vue 文件**

Run: 删除文件 `web/src/components/SwapConfirmDialog.vue`。

- [ ] **Step 9: 构建验证**

Run: `cd web && npm run build`
Expected: 构建通过；全局搜索 `pairMode` / `swapA` / `SwapConfirmDialog` 无残留引用；排班页月份切换不再被禁用。

---

## Task 6: 端到端验证

- [ ] **Step 1: 类型检查与构建**

Run: `cd web && npm run build`
Expected: 构建通过，无 TS 错误。

- [ ] **Step 2: 启动本地服务手工走查**

Run: `cd web && npm run dev`
在浏览器中按规格 §11 逐项验证：

1. 工具栏「发起换班」进入新页，月份与排班页一致，默认步骤①。
2. 班次气泡「发起换班」进入：本人可用班次已预选高亮；不可用班次忽略。
3. 步骤①可多选自己班次、再点取消；非本人班次点击提示。
4. 步骤②选对方人后，仅该人班次可点，其他人提示已锁定；点对方班次自动配给下一个未配对的我的班次。
5. 配对清单逐行可见；可删单对、可通过行内下拉改配；1:1 配满才能下一步。
6. 跨月：切月不丢已选/已配对，可在不同月份选我的与对方班次完成批量。
7. 不可选班次置灰，悬停显示原因。
8. 提交成功返回排班日历并提示；制造一个冲突（如已有待确认换班的班次）验证 409 停留本页保留已选。
9. `target_id` 取对方班次 `original_person_id`（可在提交时于 Network 面板确认请求体 `target_id` 等于对方人 id）。

- [ ] **Step 3: 回归确认**

- [ ] 排班页「📝 发起请假」「代班」「值班日志」气泡动作、导出、续展 90 天均正常。
- [ ] 排班页月份切换、回到本月正常，无禁用状态。
