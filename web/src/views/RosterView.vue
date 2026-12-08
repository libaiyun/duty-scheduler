<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import RosterCalendar from '@/components/RosterCalendar.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const month = ref(dayjs().format('YYYY-MM'))
const view = ref<'month' | 'week'>('month')
const weekStart = ref(dayjs().startOf('week'))
const items = ref<RosterItem[]>([])
const conflicts = ref<RosterItem[]>([])
const loading = ref(false)
const selected = ref<RosterItem | null>(null)
const busy = ref(false)

const myId = computed(() => auth.user?.id ?? 0)
const weekDays = computed(() =>
  Array.from({ length: 7 }, (_, i) => weekStart.value.add(i, 'day')),
)
const weekRows = computed(() =>
  weekDays.value.map((day) => ({
    day,
    items: items.value.filter((i) => i.duty_date === day.format('YYYY-MM-DD')),
  })),
)

async function load(): Promise<void> {
  loading.value = true
  try {
    const start = view.value === 'week'
      ? weekStart.value.format('YYYY-MM-DD')
      : dayjs(month.value + '-01').startOf('week').format('YYYY-MM-DD')
    const end = view.value === 'week'
      ? weekStart.value.add(6, 'day').format('YYYY-MM-DD')
      : dayjs(month.value + '-01').endOf('month').endOf('week').format('YYYY-MM-DD')
    items.value = await api.roster(start, end)
    if (auth.isDirector) conflicts.value = await api.rosterConflicts()
  } finally {
    loading.value = false
  }
}

function moveWeek(step: number): void {
  weekStart.value = weekStart.value.add(step, 'week')
  load()
}

function switchView(): void {
  if (view.value === 'month') month.value = weekStart.value.format('YYYY-MM')
  else weekStart.value = dayjs(month.value + '-01').startOf('week')
  load()
}

const TZ = '+08:00'

function onShiftClick(payload: { items: RosterItem[]; shiftDefId: number; dutyDate: string }): void {
  // 优先选我自己的那个 item，否则取第一个
  const mine = payload.items.find((i) => i.actual_person_id === myId.value)
  pick(mine ?? payload.items[0])
}

function shiftEnded(item: RosterItem): boolean {
  const now = dayjs(dayjs().format('YYYY-MM-DDTHH:mm:ss') + TZ)
  let end = dayjs(item.duty_date + 'T' + item.end_time + TZ)
  if (item.end_time <= item.start_time) {
    end = end.add(1, 'day')
  }
  return now.isAfter(end)
}

async function pick(item: RosterItem): Promise<void> {
  if (busy.value) return
  if (shiftEnded(item)) {
    ElMessage.warning('班次已结束，不可发起换班')
    return
  }
  if (item.status !== 'scheduled' || item.mark !== 'none') {
    ElMessage.warning('班次已占用，不可换班')
    return
  }
  if (item.actual_person_id === myId.value) {
    selected.value = selected.value?.id === item.id ? null : item
    if (selected.value) ElMessage.info('已选中你的班次，请再点击对方班次发起换班')
    return
  }
  if (!selected.value) {
    ElMessage.info('请先选择自己的一个班次')
    return
  }
  if (shiftEnded(selected.value) || selected.value.mark !== 'none') {
    selected.value = null
    ElMessage.warning('已选班次已结束/占用，请重新选择')
    return
  }
  const mine = selected.value
  busy.value = true
  try {
    await ElMessageBox.confirm(
      `将你的「${mine.duty_date} ${mine.shift_name}」与对方的「${item.duty_date} ${item.shift_name}」互换？`,
      '发起换班',
    )
    await api.createSwap(item.actual_person_id, [
      { initiator_shift_id: mine.id, target_shift_id: item.id },
    ])
    ElMessage.success('换班申请已发送，等待对方确认')
    selected.value = null
  } catch (e) {
    if (e !== 'cancel') return
  } finally {
    busy.value = false
  }
}

async function resolveConflict(item: RosterItem, action: 'keep' | 'apply'): Promise<void> {
  await api.resolveConflict(item.id, action)
  ElMessage.success('已处理')
  await load()
}

async function extend(): Promise<void> {
  await api.extendRoster()
  ElMessage.success('已续展未来 90 天排班')
  await load()
}

watch(month, load)
onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <div class="switcher">
        <el-radio-group v-model="view" @change="switchView">
          <el-radio-button value="month">月历</el-radio-button>
          <el-radio-button value="week">周历</el-radio-button>
        </el-radio-group>
        <el-date-picker v-if="view === 'month'" v-model="month" type="month" value-format="YYYY-MM" :clearable="false" @change="load" />
        <div v-else class="week-nav">
          <el-button size="small" @click="moveWeek(-1)">上一周</el-button>
          <span>{{ weekStart.format('MM-DD') }} ~ {{ weekStart.add(6, 'day').format('MM-DD') }}</span>
          <el-button size="small" @click="moveWeek(1)">下一周</el-button>
        </div>
      </div>
      <div>
        <el-button v-if="auth.isDirector" @click="extend">续展 90 天</el-button>
      </div>
    </div>

    <el-alert v-if="selected" :closable="false" type="warning" show-icon
              :title="`已选中：${selected.duty_date} ${selected.shift_name}，点击对方班次完成换班配对`" />

    <RosterCalendar v-if="view === 'month'" :month="month" :items="items" :my-id="myId" @shift-click="onShiftClick" />

    <div v-else class="week-list">
      <el-card v-for="row in weekRows" :key="row.day.format('YYYY-MM-DD')" class="week-day">
        <div class="week-head">
          <b>{{ row.day.format('MM-DD') }} 周{{ ['日', '一', '二', '三', '四', '五', '六'][row.day.day()] }}</b>
        </div>
        <div v-for="item in row.items" :key="item.id" class="week-item"
             :class="{ mine: item.actual_person_id === myId, picked: selected?.id === item.id }"
             @click="pick(item)">
          <span>{{ item.shift_name }} {{ item.start_time }}-{{ item.end_time <= item.start_time ? '次日' : '' }}{{ item.end_time }}</span>
          <span v-if="item.mark !== 'none'" class="tag">{{ { swap: '换', cover: '顶', substitute: '代' }[item.mark] }}</span>
          <span v-if="item.status === 'leave_pending'" class="tag danger">请假中</span>
        </div>
        <div v-if="!row.items.length" class="hint">无排班</div>
      </el-card>
    </div>

    <el-card v-if="auth.isDirector && conflicts.length" style="margin-top: 12px">
      <template #header>冲突待处理（{{ conflicts.length }}）</template>
      <el-table :data="conflicts" size="small">
        <el-table-column prop="duty_date" label="日期" width="110" />
        <el-table-column prop="shift_name" label="班次" width="100" />
        <el-table-column prop="conflict_reason" label="原因" />
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button text type="primary" @click="resolveConflict(row, 'keep')">保留</el-button>
            <el-button text type="warning" @click="resolveConflict(row, 'apply')">按模板</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.switcher { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.week-nav { display: flex; align-items: center; gap: 8px; }
.week-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.week-head { margin-bottom: 6px; }
.week-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 8px; margin-bottom: 4px; border-radius: 6px; background: #ecf5ff; color: #409eff; cursor: pointer; font-size: 12px; }
.week-item.mine { background: #f0f9eb; color: #67c23a; }
.week-item.picked { outline: 2px solid #e6a23c; }
.tag { background: #fdf6ec; color: #e6a23c; border-radius: 4px; padding: 0 4px; font-size: 11px; }
.tag.danger { background: #fef0f0; color: #f56c6c; }
.hint { color: #909399; font-size: 12px; }
</style>
