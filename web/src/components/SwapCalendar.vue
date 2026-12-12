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
