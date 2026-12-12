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

function onTargetSelect(v: number | null | undefined) {
  onTargetChange(v ?? null)
}
function onReassignMine(mineId: number, v: number | null | undefined) {
  const p = pairOfMine(mineId)
  if (p && typeof v === 'number') reassign(p.their.id, v)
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
            @update:model-value="onTargetSelect"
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
              @update:model-value="onReassignMine(m.id, $event)"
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
.hint { font-size: 12px; color: #606266; background: #ecf5ff; border: 1px solid #d9ecff; border-radius: 4px; padding: 6px 8px; }
.target-row { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.target-label { color: #606266; }
.target-tip { font-size: 11px; color: #909399; }
.pair-list { display: flex; flex-direction: column; gap: 5px; overflow-y: auto; flex: 1; min-height: 0; }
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
.panel-foot { flex: none; display: flex; align-items: center; justify-content: space-between; border-top: 1px solid #ebeef5; padding-top: 7px; }
.count { font-size: 12px; color: #606266; }
.foot-actions { display: flex; align-items: center; gap: 6px; }
.cal-wrap { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
.legend { flex: none; display: flex; gap: 14px; font-size: 11px; color: #606266; flex-wrap: wrap; }
.legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 2px; vertical-align: middle; margin-right: 4px; }
.mine-dot { background: #dbeafe; border: 1px solid #93c5fd; }
.theirs-dot { background: #dcfce7; border: 1px solid #86efac; }
.dim-dot { background: #f5f7fa; border: 1px solid #e4e7ed; opacity: 0.55; }
.dis-dot { background: #f5f7fa; border: 1px dashed #c0c4cc; }
@media (max-width: 1024px) {
  /* 窄屏：高度交给页面滚动，配对面板压缩为顶部区域 */
  .page { height: auto; padding: 8px 10px 12px; }
  .body { flex-direction: column; }
  .panel { flex: none; width: 100%; }
  .pair-list { max-height: 132px; flex: none; }
  .stepper { order: 3; flex: 1 0 100%; max-width: none; margin-top: 4px; }
}
</style>
