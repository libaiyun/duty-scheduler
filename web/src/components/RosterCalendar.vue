<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'
import RosterCell from './RosterCell.vue'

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

const emit = defineEmits<{
  (e: 'shift-click', payload: { items: RosterItem[]; shiftDefId: number; dutyDate: string; originalEvent?: MouseEvent }): void
}>()

const monthStart = computed(() => dayjs(props.month + '-01'))

/** 6 周 × 7 天 — 从当月第一天所在周的周一开始 */
const weeks = computed(() => {
  const start = monthStart.value.startOf('week')
  return Array.from({ length: 6 }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items.filter((i) => i.duty_date === key)
}

function onShiftClick(day: dayjs.Dayjs, group: { items: RosterItem[]; shiftDefId: number; originalEvent?: MouseEvent }): void {
  emit('shift-click', {
    items: group.items,
    shiftDefId: group.shiftDefId,
    dutyDate: day.format('YYYY-MM-DD'),
    originalEvent: group.originalEvent,
  })
}
</script>

<template>
  <div class="calendar">
    <div class="weekday" v-for="(w, idx) in ['一', '二', '三', '四', '五', '六', '日']" :key="w"
         :class="{ weekend: idx >= 5 }">
      {{ w }}
    </div>

    <template v-for="(week, wi) in weeks" :key="wi">
      <RosterCell
        v-for="day in week"
        :key="day.format('YYYY-MM-DD')"
        :day="day"
        :items="itemsOf(day)"
        :my-id="myId"
        :month-start="monthStart"
        :highlighted-keys="highlightedKeys"
        :leave-mode="leaveMode"
        :leave-selected-ids="leaveSelectedIds"
        :leave-disabled="leaveDisabled"
        @shift-click="(g) => onShiftClick(day, g)"
      />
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
</style>
