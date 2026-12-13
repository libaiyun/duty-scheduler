<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import RosterCalendar from '@/components/RosterCalendar.vue'
import ShiftPopover from '@/components/ShiftPopover.vue'
import type { ShiftAction } from '@/components/ShiftPopover.vue'
import SubstituteDialog from '@/components/SubstituteDialog.vue'
import ConflictDialog from '@/components/ConflictDialog.vue'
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

// ============== VIEW FILTER / JUMP ==============
const onlyMine = ref(false)
const jumpDate = ref('')
const highlightKeys = ref<Set<string>>(new Set())
const flashDate = ref('')

/** 只影响展示；冲突计数仍按全量 items 统计 */
const visibleItems = computed(() =>
  onlyMine.value ? items.value.filter((i) => i.actual_person_id === myId.value) : items.value,
)

// ============== POPOVER ==============
const popoverVisible = ref(false)
const popoverGroup = ref<RosterItem[]>([])
const popoverStyle = ref<Record<string, string>>({})

// ============== DIALOGS ==============
const subDialogVisible = ref(false)
const conflictDialogVisible = ref(false)
const subGroup = ref<RosterItem[]>([])
const persons = ref<{ id: number; name: string }[]>([])

// ============== POPOVER CLOSE: click-outside + ESC ==============
function onDocClick(e: MouseEvent) {
  if (!popoverVisible.value) return
  const t = e.target as HTMLElement
  // 忽略 popover 本身 + 内部元素
  if (t.closest('.shift-popover')) return
  // 忽略 chip（桌面月视图）与 block（窄屏日列表）本身
  if (t.closest('.chip') || t.closest('.block')) return
  popoverVisible.value = false
}
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    popoverVisible.value = false
  }
}

// ============== DIRECTOR CONFLICT ==============
const conflictDays = computed(() => {
  const s = new Set<string>()
  for (const it of items.value) if (it.status === 'conflict') s.add(it.duty_date)
  return s
})
const conflictCount = computed(() => conflictDays.value.size)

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
      .filter(p => p.status === 'active' && p.id !== myId.value)
      .map(p => ({ id: p.id, name: p.name }))
  } catch { /* ignore */ }
}

// ============== MONTH NAV ==============
function gotoMonth(dir: number) {
  month.value = dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM')
}
function goToday(): void {
  const today = dayjs().format('YYYY-MM-DD')
  month.value = today.slice(0, 7)
  nextTick(() => scrollToDate(today))
}

function scrollToDate(d: string): void {
  document.querySelector(`[data-date="${d}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

/** 跳到指定日期：必要时切月，然后滚动定位并高亮 2 秒 */
async function onJumpDate(d: string): Promise<void> {
  if (!d) return
  const m = d.slice(0, 7)
  if (m !== month.value) {
    month.value = m
    await load()
  }
  await nextTick()
  scrollToDate(d)
  flash(d)
}

function flash(d: string): void {
  highlightKeys.value = new Set(
    items.value.filter((i) => i.duty_date === d).map((i) => `${d}-${i.shift_def_id}`),
  )
  flashDate.value = d
  window.setTimeout(() => {
    highlightKeys.value = new Set()
    flashDate.value = ''
  }, 2000)
}

/** 跳转独立请假页；气泡入口额外带本人原值班班次作为预选 */
function goLeaveApply(preselect: RosterItem[] = []) {
  const ids = preselect
    .filter((it) => it.original_person_id === myId.value && it.actual_person_id === myId.value)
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
    .filter((it) => it.original_person_id === myId.value && it.actual_person_id === myId.value)
    .map((it) => it.id)
  router.push({
    name: 'swap-apply',
    query: ids.length
      ? { month: month.value, shift: ids.join(',') }
      : { month: month.value },
  })
}

// ============== SHIFT CLICK — KEY ORCHESTRATION ==============
async function onShiftClick(payload: { items: RosterItem[]; shiftDefId: number; dutyDate: string; originalEvent?: MouseEvent }) {
  // --- DEFAULT: show popover ---
  popoverGroup.value = payload.items
  if (payload.originalEvent) {
    const popoverW = 300 // 与 ShiftPopover min/max-width 对齐
    const popoverH = 280 // 估算最大高度（值班人 + 操作按钮）
    const ev = payload.originalEvent
    const maxLeft = Math.max(8, window.innerWidth - popoverW - 16)
    // 下方空间不足则向上弹出，避免底部溢出可视区
    let top = ev.clientY + 8
    if (top + popoverH > window.innerHeight) {
      top = Math.max(8, ev.clientY - popoverH - 8)
    }
    popoverStyle.value = {
      position: 'fixed',
      top: top + 'px',
      left: Math.max(8, Math.min(ev.clientX + 8, maxLeft)) + 'px',
      zIndex: '2000',
    }
  }
  popoverVisible.value = true
}

// ============== POPOVER ACTION ==============
function onPopoverAction(action: ShiftAction) {
  popoverVisible.value = false
  switch (action.kind) {
    case 'swap':
      goSwapApply(popoverGroup.value)
      break
    case 'substitute': {
      const mine = popoverGroup.value.filter((it) => it.original_person_id === myId.value && it.actual_person_id === myId.value)
      if (!mine.length) {
        ElMessage.warning('只能对自己的原值班班次发起代班')
        break
      }
      subGroup.value = mine
      subDialogVisible.value = true
      loadPersons()
      break
    }
    case 'leave':
      goLeaveApply(popoverGroup.value)
      break
  }
}

// ============== DIRECTOR EXTEND ==============
async function extendRoster(): Promise<void> {
  try {
    await ElMessageBox.confirm(
      '将按排班模板生成未来 90 天的班次；已存在的日期会跳过，可能产生冲突需要处理。继续？',
      '续展未来 90 天',
      { type: 'warning', confirmButtonText: '继续续展', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const { created } = await api.extendRoster()
    await load()
    const extra = conflictCount.value > 0 ? `，当前有 ${conflictCount.value} 个冲突待处理` : ''
    const msg = `已续展：新增 ${created} 个班次${extra}`
    if (conflictCount.value > 0) ElMessage.warning(msg)
    else ElMessage.success(msg)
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
    ElMessage.success('值班表已导出')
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
})
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- ====== TOP TOOLBAR ====== -->
    <div class="toolbar">
      <div class="toolbar-left">
        <span class="title">📅 排班日历</span>
        <el-button size="small" @click="gotoMonth(-1)">‹ 上月</el-button>
        <el-date-picker
          v-model="month"
          type="month"
          value-format="YYYY-MM"
          :clearable="false"
          size="small"
          style="width: 150px"
        />
        <el-button size="small" @click="gotoMonth(1)">下月 ›</el-button>
        <el-button size="small" @click="goToday">今天</el-button>
        <el-date-picker
          v-model="jumpDate"
          type="date"
          value-format="YYYY-MM-DD"
          :clearable="false"
          size="small"
          placeholder="跳转日期"
          style="width: 140px"
          @change="onJumpDate"
        />
        <label class="filter-label">
          <el-switch v-model="onlyMine" size="small" />
          <span>只看我的班</span>
        </label>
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
        <el-button v-if="auth.isDirector && conflictCount > 0" size="small" type="warning" @click="conflictDialogVisible = true">
          ⚠ 处理冲突 {{ conflictCount }}
        </el-button>
      </div>
    </div>

    <!-- ====== CALENDAR ====== -->
    <div class="calendar-wrap">
      <RosterCalendar
        :month="month"
        :items="visibleItems"
        :my-id="myId"
        :highlighted-keys="highlightKeys"
        :highlight-date="flashDate"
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
    <SubstituteDialog
      v-model:visible="subDialogVisible"
      :shift-group="subGroup"
      :persons="persons"
      @submitted="load"
    />
    <ConflictDialog v-model:visible="conflictDialogVisible" @resolved="load" />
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

.filter-label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
  cursor: pointer;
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
  width: 20px;
  height: 20px;
  line-height: 20px;
  text-align: center;
  border-radius: 3px;
  font-size: 12px;
  font-weight: 700;
  margin-right: 2px;
}

.dot-conflict { background: #fdf6ec; color: #e6a23c; }
.dot-leave    { background: #fef0f0; color: #f56c6c; }
.dot-swap     { background: #ecf5ff; color: #409eff; }
.dot-cover    { background: #f0f9eb; color: #67c23a; }
.dot-sub      { background: #f4f4f5; color: #909399; }
</style>
