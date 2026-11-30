<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import dayjs from 'dayjs'
import { computed, ref } from 'vue'

import { api, type DutyShiftItem } from '@/api/endpoints'
import { session } from '@/stores/session'

const items = ref<DutyShiftItem[]>([])
const month = ref(dayjs())
const mineOnly = ref(true)

const grouped = computed(() => {
  const list = items.value.filter((i) => !mineOnly.value || i.actual_person_id === session.profile?.person_id)
  const map: Record<string, DutyShiftItem[]> = {}
  for (const i of list) {
    map[i.duty_date] = map[i.duty_date] ?? []
    map[i.duty_date].push(i)
  }
  return Object.entries(map).sort(([a], [b]) => a.localeCompare(b))
})

const markLabel: Record<string, string> = { none: '', swap: '换', cover: '顶', substitute: '代' }

async function load(): Promise<void> {
  const from = month.value.startOf('month').format('YYYY-MM-DD')
  const to = month.value.endOf('month').format('YYYY-MM-DD')
  items.value = await api.roster(from, to)
}

function shiftMonth(step: number): void {
  month.value = month.value.add(step, 'month')
  load()
}

function onMineOnlyChange(e: any): void {
  mineOnly.value = e.detail.value
}

onShow(load)
</script>

<template>
  <view>
    <view class="card row">
      <button size="mini" @click="shiftMonth(-1)">上一月</button>
      <text>{{ month.format('YYYY 年 MM 月') }}</text>
      <button size="mini" @click="shiftMonth(1)">下一月</button>
    </view>
    <view class="card row">
      <text>仅看我的班次</text>
      <switch :checked="mineOnly" @change="onMineOnlyChange" />
    </view>
    <view v-for="[date, shifts] in grouped" :key="date" class="card">
      <view class="date">{{ date }}</view>
      <view v-for="s in shifts" :key="s.id" class="row shift">
        <text>{{ s.shift_name }} {{ s.start_time }}-{{ s.end_time }}</text>
        <view>
          <text v-if="s.mark !== 'none'" class="tag">{{ markLabel[s.mark] }}</text>
          <text v-if="s.status === 'leave_pending'" class="tag danger">假</text>
        </view>
      </view>
    </view>
    <view v-if="!grouped.length" class="card muted">本月暂无班次</view>
  </view>
</template>

<style>
.date { font-weight: 600; margin-bottom: 6px; }
.tag { background: #fdf6ec; color: #e6a23c; border-radius: 4px; padding: 1px 6px; margin-left: 6px; font-size: 12px; }
.tag.danger { background: #fef0f0; color: #f56c6c; }
</style>
