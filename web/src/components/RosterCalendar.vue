<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  selectedId: number | null
}>()

const emit = defineEmits<{
  (e: 'pick', item: RosterItem): void
}>()

const markLabel: Record<string, string> = { none: '', swap: '换', cover: '顶', substitute: '代' }

const weeks = computed(() => {
  const first = dayjs(props.month + '-01')
  const start = first.startOf('week')
  const days = Array.from({ length: 42 }, (_, i) => start.add(i, 'day'))
  const groups: dayjs.Dayjs[][] = []
  for (let i = 0; i < 42; i += 7) groups.push(days.slice(i, i + 7))
  return groups
})

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  return props.items.filter((i) => i.duty_date === day.format('YYYY-MM-DD'))
}

function chipClass(item: RosterItem): Record<string, boolean> {
  return {
    mine: item.actual_person_id === props.myId,
    selected: props.selectedId === item.id,
    pending: item.status === 'leave_pending',
    conflict: item.status === 'conflict',
  }
}
</script>

<template>
  <div class="calendar">
    <div class="weekday" v-for="w in ['日', '一', '二', '三', '四', '五', '六']" :key="w">{{ w }}</div>
    <template v-for="(week, wi) in weeks" :key="wi">
      <div v-for="day in week" :key="day.format('YYYY-MM-DD')" class="cell"
           :class="{ outside: day.month() !== dayjs(month + '-01').month(), today: day.isSame(dayjs(), 'day') }">
        <div class="date">{{ day.date() }}</div>
        <div v-for="item in itemsOf(day)" :key="item.id" class="chip" :class="chipClass(item)"
             :title="`${item.shift_name} ${item.start_time}-${item.end_time <= item.start_time ? '次日' : ''}${item.end_time}`" @click="emit('pick', item)">
          <span class="name">{{ item.shift_name }}</span>
          <span v-if="item.mark !== 'none'" class="mark">{{ markLabel[item.mark] }}</span>
          <span v-if="item.status === 'leave_pending'" class="mark">假</span>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }
.weekday { text-align: center; color: #909399; font-size: 12px; padding: 4px 0; }
.cell { min-height: 92px; background: #fff; border: 1px solid #ebeef5; border-radius: 6px; padding: 4px; }
.cell.outside { opacity: 0.45; }
.cell.today { border-color: #409eff; }
.date { font-size: 12px; color: #909399; margin-bottom: 2px; }
.chip { display: flex; align-items: center; gap: 2px; font-size: 11px; line-height: 18px; padding: 0 4px; margin-bottom: 2px; border-radius: 4px; background: #ecf5ff; color: #409eff; cursor: pointer; overflow: hidden; }
.chip.mine { background: #f0f9eb; color: #67c23a; }
.chip.selected { outline: 2px solid #e6a23c; }
.chip.pending { background: #fef0f0; color: #f56c6c; }
.chip.conflict { background: #fdf6ec; color: #e6a23c; }
.name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mark { font-size: 10px; }
@media (max-width: 768px) {
  .cell { min-height: 64px; }
  .chip { font-size: 10px; }
}
</style>
