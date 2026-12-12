<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import RosterCalendar from '@/components/RosterCalendar.vue'
import ShiftPopover from '@/components/ShiftPopover.vue'
import type { ShiftAction } from '@/components/ShiftPopover.vue'
import SubstituteDialog from '@/components/SubstituteDialog.vue'
import SwapConfirmDialog from '@/components/SwapConfirmDialog.vue'
import { useAuthStore } from '@/stores/auth'

// ============== AUTH ==============
const auth = useAuthStore()
const myId = computed(() => auth.user?.id ?? 0)
const router = useRouter()

// ============== BASIC STATE ==============
const month = ref(dayjs().format('YYYY-MM'))
const items = ref<RosterItem[]>([])
const loading = ref(false)
const exporting = ref(false)

// ============== PAIR MODE STATE MACHINE ==============
type PairMode = null | 'swap' | 'swap-batch'
const pairMode = ref<PairMode>(null)
const swapA = ref<RosterItem | null>(null)          // 单对单 A
const swapBatchMine = ref<RosterItem[]>([])         // 批量第一步收集
const swapBatchTheirs = ref<RosterItem[]>([])       // 批量第二步收集
const batchStep = ref<'mine' | 'theirs'>('mine')    // 批量当前步

// ============== POPOVER ==============
const popoverVisible = ref(false)
const popoverGroup = ref<RosterItem[]>([])
const popoverStyle = ref<Record<string, string>>({})

// ============== DIALOGS ==============
const swapDialogVisible = ref(false)
const swapPairs = ref<{ a: RosterItem; b: RosterItem }[]>([])

const subDialogVisible = ref(false)
const subGroup = ref<RosterItem[]>([])
const persons = ref<{ id: number; name: string }[]>([])

// ============== POPOVER CLOSE: click-outside + ESC ==============
function onDocClick(e: MouseEvent) {
  if (!popoverVisible.value) return
  const t = e.target as HTMLElement
  // 忽略 popover 本身 + 内部元素
  if (t.closest('.shift-popover')) return
  // 忽略 chip 本身（chip click 会触发新 popover 或配对流程）
  if (t.closest('.chip')) return
  popoverVisible.value = false
}
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    popoverVisible.value = false
    if (pairMode.value) {
      resetPairMode()
      ElMessage.info('已取消配对')
    }
  }
}

// ============== HIGHLIGHT KEYS ==============
/** 换班/批量换班模式下需要高亮的 chip keys: `${dutyDate}-${shiftDefId}` */
const highlightedKeys = computed(() => {
  const s = new Set<string>()
  if (pairMode.value === 'swap' && swapA.value) {
    s.add(`${swapA.value.duty_date}-${swapA.value.shift_def_id}`)
  } else if (pairMode.value === 'swap-batch') {
    for (const it of swapBatchMine.value) {
      s.add(`${it.duty_date}-${it.shift_def_id}`)
    }
    for (const it of swapBatchTheirs.value) {
      s.add(`${it.duty_date}-${it.shift_def_id}`)
    }
  }
  return s
})

// ============== DIRECTOR CONFLICT ==============
const conflictDays = computed(() => {
  const s = new Set<string>()
  for (const it of items.value) if (it.status === 'conflict') s.add(it.duty_date)
  return s
})
const conflictCount = computed(() => conflictDays.value.size)

// ============== PAIR MODE BANNER ==============
const pairModeBanner = computed(() => {
  if (!pairMode.value) return null
  if (pairMode.value === 'swap' && swapA.value) {
    return `🔄 换班配对中 · A已选：${swapA.value.duty_date} ${swapA.value.shift_name}，请点 B 班次完成配对`
  }
  if (pairMode.value === 'swap-batch') {
    if (batchStep.value === 'mine') {
      return `🔄 批量换班（步骤1/2）：已收集 ${swapBatchMine.value.length} 个"我的班次"，继续点或结束`
    }
    return `🔄 批量换班（步骤2/2）：已收集 ${swapBatchTheirs.value.length} / 目标 ${swapBatchMine.value.length} 个"对方班次"`
  }
  return null
})

// ============== DATA LOADING ==============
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
    const list: PersonOut[] = await api.persons()
    persons.value = list
      .filter(p => p.status === 'active')
      .map(p => ({ id: p.id, name: p.name }))
  } catch { /* ignore */ }
}

// ============== MONTH NAV ==============
function gotoMonth(dir: number) {
  month.value = dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM')
}
function gotoToday() { month.value = dayjs().format('YYYY-MM') }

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

// ============== RESET ==============
function resetPairMode() {
  pairMode.value = null
  swapA.value = null
  swapBatchMine.value = []
  swapBatchTheirs.value = []
  batchStep.value = 'mine'
}

// ============== SHIFT CLICK — KEY ORCHESTRATION ==============
async function onShiftClick(payload: { items: RosterItem[]; shiftDefId: number; dutyDate: string; originalEvent?: MouseEvent }) {
  // --- PAIR MODE: 单对单 swap 第二步 ---
  if (pairMode.value === 'swap' && swapA.value) {
    const b = payload.items.find(i => i.id !== swapA.value!.id) ?? payload.items[0]
    if (b.id === swapA.value.id) {
      ElMessage.warning('不能选同一个班次')
      return
    }
    swapPairs.value = [{ a: swapA.value, b }]
    swapDialogVisible.value = true
    resetPairMode()
    popoverVisible.value = false
    return
  }

  // --- PAIR MODE: 批量 swap ---
  if (pairMode.value === 'swap-batch') {
    const clickedMine = payload.items.some(i => i.actual_person_id === myId.value)
    if (batchStep.value === 'mine') {
      // 收集"我的班次"
      const mineItems = payload.items.filter(i => i.actual_person_id === myId.value)
      if (!mineItems.length) {
        ElMessage.warning('步骤1请选择有你参与的班次')
        return
      }
      for (const it of mineItems) {
        if (!swapBatchMine.value.find(x => x.id === it.id)) {
          swapBatchMine.value.push(it)
        }
      }
    } else {
      // 收集"对方班次"
      for (const it of payload.items) {
        if (!swapBatchTheirs.value.find(x => x.id === it.id)) {
          swapBatchTheirs.value.push(it)
        }
      }
      // 如果已收集的对方数量 >= 我方数量，自动配对
      if (swapBatchTheirs.value.length >= swapBatchMine.value.length && swapBatchMine.value.length > 0) {
        const n = swapBatchMine.value.length
        swapPairs.value = swapBatchMine.value.slice(0, n).map((a, i) => ({
          a,
          b: swapBatchTheirs.value[i],
        }))
        swapDialogVisible.value = true
        resetPairMode()
        popoverVisible.value = false
        return
      }
    }
    return
  }

  // --- DEFAULT: show popover ---
  popoverGroup.value = payload.items
  if (payload.originalEvent) {
    const popoverW = 300 // 与 ShiftPopover min/max-width 对齐
    const maxLeft = window.innerWidth - popoverW - 16
    popoverStyle.value = {
      position: 'fixed',
      top: Math.min(payload.originalEvent.clientY + 8, window.innerHeight - 200) + 'px',
      left: Math.min(payload.originalEvent.clientX + 8, maxLeft) + 'px',
      zIndex: '2000',
    }
  }
  popoverVisible.value = true
}

// ============== BATCH SWAP ==============
function startBatchSwap(): void {
  pairMode.value = 'swap-batch'
  batchStep.value = 'mine'
  swapBatchMine.value = []
  swapBatchTheirs.value = []
  popoverVisible.value = false
  ElMessage.info('批量换班第一步：依次点多个自己的班次')
}

// ============== POPOVER ACTION ==============
function onPopoverAction(action: ShiftAction) {
  popoverVisible.value = false
  switch (action.kind) {
    case 'swap':
      goSwapApply(popoverGroup.value)
      break
    case 'substitute':
      subGroup.value = popoverGroup.value
      subDialogVisible.value = true
      loadPersons()
      break
    case 'leave':
      goLeaveApply(popoverGroup.value)
      break
    case 'log':
      ElMessage.info('值班日志入口')
      break
  }
}

// ============== BATCH STEP FINISH ==============
function finishBatchMine() {
  if (swapBatchMine.value.length === 0) {
    ElMessage.warning('请先点选至少 1 个自己的班次')
    return
  }
  batchStep.value = 'theirs'
  ElMessage.info(`步骤1完成，共 ${swapBatchMine.value.length} 个"我的班次"；现在请依次点选同等数量的"对方班次"`)
}

function cancelPairMode() {
  resetPairMode()
  ElMessage.info('已取消配对')
}

// ============== SWAP CONFIRM ==============
async function onSwapConfirm() {
  try {
    if (pairMode.value === 'swap' && swapA.value && swapPairs.value.length === 1) {
      const b = swapPairs.value[0].b
      await api.createSwap(b.actual_person_id, [{
        initiator_shift_id: swapPairs.value[0].a.id,
        target_shift_id: b.id,
      }])
    } else if (swapPairs.value.length > 0) {
      // 批量 —— 用第一个 B 的 actual_person_id 作为 target
      await api.createSwap(
        swapPairs.value[0].b.actual_person_id,
        swapPairs.value.map(p => ({ initiator_shift_id: p.a.id, target_shift_id: p.b.id })),
      )
    }
    ElMessage.success('换班申请已发送')
    swapDialogVisible.value = false
    swapPairs.value = []
    resetPairMode()
    await load()
  } catch { /* axios interceptor handles errors */ }
}

// ============== DIRECTOR EXTEND ==============
async function extendRoster() {
  try {
    await api.extendRoster()
    ElMessage.success('已续展未来 90 天')
    await load()
  } catch { /* axios interceptor handles errors */ }
}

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

// ============== LIFECYCLE ==============
watch(month, async () => {
  await load()
})
onMounted(async () => {
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onKeydown)
  await load()
  await loadPersons()
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKeydown)
  resetPairMode()
})
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- ====== TOP TOOLBAR ====== -->
    <div class="toolbar">
      <div class="toolbar-left">
        <span class="title">📅 排班日历</span>
        <el-button size="small" :disabled="pairMode !== null" @click="gotoMonth(-1)">‹ 上月</el-button>
        <el-date-picker
          v-model="month"
          type="month"
          value-format="YYYY-MM"
          :clearable="false"
          size="small"
          style="width: 150px"
        />
        <el-button size="small" :disabled="pairMode !== null" @click="gotoMonth(1)">下月 ›</el-button>
        <el-button size="small" @click="gotoToday">📅 回到本月</el-button>
      </div>
      <div class="toolbar-right">
        <el-button size="small" type="success" plain :loading="exporting" @click="exportRoster">
          ⬇ 导出值班表
        </el-button>
        <el-button
          v-if="auth.isOperator"
          size="small"
          type="danger"
          plain
          :disabled="pairMode !== null"
          @click="goLeaveApply()"
        >
          📝 发起请假
        </el-button>
        <el-button size="small" type="primary" plain @click="goSwapApply()">
          🔄 发起换班
        </el-button>
        <el-button v-if="auth.isDirector" size="small" type="success" @click="extendRoster">
          ↻ 续展 90 天
        </el-button>
        <el-button v-if="auth.isDirector && conflictCount > 0" size="small" type="warning">
          ⚠ 冲突 {{ conflictCount }}
        </el-button>
      </div>
    </div>

    <!-- ====== PAIR MODE BANNER ====== -->
    <el-alert
      v-if="pairModeBanner"
      type="warning"
      show-icon
      :closable="false"
      class="pair-banner"
    >
      <template #title>
        <span>{{ pairModeBanner }}</span>
        <el-button
          v-if="pairMode === 'swap-batch' && batchStep === 'mine' && swapBatchMine.length > 0"
          size="small"
          type="primary"
          link
          style="margin-left: 12px"
          @click="finishBatchMine"
        >完成步骤1 →</el-button>
        <el-button size="small" link style="margin-left: 8px" @click="cancelPairMode">取消</el-button>
      </template>
    </el-alert>

    <!-- ====== CALENDAR ====== -->
    <div class="calendar-wrap">
      <RosterCalendar
        :month="month"
        :items="items"
        :my-id="myId"
        :highlighted-keys="highlightedKeys"
        @shift-click="onShiftClick"
      />
    </div>

    <!-- ====== LEGEND ====== -->
    <div class="legend">
      <span><b>加粗名</b> = 我</span>
      <span class="dot-conflict">⚠</span> 冲突
      <span class="dot-leave">假</span> 请假中
      <span class="dot-swap">↔</span> 换班中
      <span class="dot-cover">↑</span> 顶班中
      <span class="dot-sub">→</span> 代班中
    </div>

    <!-- ====== POPOVER (floating at click coords) ====== -->
    <ShiftPopover
      :visible="popoverVisible"
      :items="popoverGroup"
      :my-id="myId"
      :can-request-leave="auth.isOperator"
      :style="popoverStyle"
      @action="onPopoverAction"
      @close="popoverVisible = false"
    />

    <!-- ====== DIALOGS ====== -->
    <SwapConfirmDialog
      v-model:visible="swapDialogVisible"
      :pairs="swapPairs"
      @confirm="onSwapConfirm"
    />

    <SubstituteDialog
      v-model:visible="subDialogVisible"
      :shift-group="subGroup"
      :persons="persons"
      @submitted="load"
    />
  </div>
</template>

<style scoped>
.page {
  padding: 16px;
}

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
  margin-right: 4px;
}

.pair-banner {
  margin-bottom: 12px;
}

.calendar-wrap {
  margin-bottom: 12px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 12px;
  color: #606266;
  padding: 8px 12px;
  background: #f5f7fa;
  border-radius: 4px;
  align-items: center;
}

.legend b {
  color: #409eff;
}

.dot-conflict, .dot-leave, .dot-swap, .dot-cover, .dot-sub {
  display: inline-block;
  width: 18px;
  height: 18px;
  line-height: 18px;
  text-align: center;
  border-radius: 3px;
  font-size: 11px;
  margin-right: 2px;
}

.dot-conflict { background: #fdf6ec; color: #e6a23c; }
.dot-leave    { background: #fef0f0; color: #f56c6c; }
.dot-swap     { background: #ecf5ff; color: #409eff; }
.dot-cover    { background: #f0f9eb; color: #67c23a; }
.dot-sub      { background: #f4f4f5; color: #909399; }
</style>
