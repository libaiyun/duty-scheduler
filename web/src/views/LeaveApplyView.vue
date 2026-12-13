<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOption, LeavePick } from '@/api/types'
import CompactLeaveCalendar from '@/components/CompactLeaveCalendar.vue'
import { hm } from '@/utils/time'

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
    const created = await api.createLeave({
      leave_type: leaveType.value,
      reason: remark.value.trim() || leaveType.value,
      shift_ids: selected.value.map((p) => p.duty_shift_id),
    })
    ElMessage.success('请假已提交')
    router.push({ name: 'leave-detail', params: { id: created.id }, query: { submitted: '1' } })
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
            style="width: 100%; box-sizing: border-box"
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
              <span class="sel-time">{{ hm(p.start_time) }}-{{ hm(p.end_time) }}</span>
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
  --el-date-editor-width: 100%;
  --el-date-editor-daterange-width: 100%;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
}

.range-picker :deep(.el-range-input) {
  min-width: 0;
}

.range-picker :deep(.el-range-separator) {
  flex-shrink: 0;
  padding: 0 4px;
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
