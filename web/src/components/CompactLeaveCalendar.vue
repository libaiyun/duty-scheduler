<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { LeaveOption } from '@/api/types'
import { hm } from '@/utils/time'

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
  return `${hm(option.start_time)}-${nextDay}${hm(option.end_time)}`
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
  grid-template-columns: repeat(7, minmax(0, 1fr));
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
  min-width: 0;
  min-height: 64px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow: hidden;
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
  min-width: 0;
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
  flex-shrink: 1;
  font-weight: 700;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.shift-time {
  min-width: 0;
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
