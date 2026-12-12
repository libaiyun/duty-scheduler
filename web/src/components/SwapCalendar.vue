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
          <span class="wd">{{ ['日', '一', '二', '三', '四', '五', '六'][day.day()] }}</span>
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
  flex: 1;
  min-height: 0;
  display: grid;
  /* minmax(0,1fr)：允许列被压缩，避免整页横向溢出 */
  grid-template-columns: repeat(7, minmax(0, 1fr));
  grid-template-rows: auto repeat(6, minmax(0, 1fr));
  gap: 4px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}
.weekday {
  text-align: center;
  color: #909399;
  font-size: 11px;
  padding: 0;
  line-height: 16px;
  font-weight: 500;
}
.weekday.weekend { color: #f56c6c; }
.cell {
  min-height: 0;
  min-width: 0;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 5px;
  padding: 2px 3px;
  display: flex;
  flex-direction: column;
  gap: 1px;
  /* 单日班次过多时仅单元格内部滚动，页面不滚动 */
  overflow-y: auto;
  overflow-x: hidden;
}
.cell.outside { opacity: 0.45; }
.cell.today { border-color: #409eff; }
.date-row { display: flex; align-items: center; gap: 3px; flex: none; line-height: 14px; }
.date-num { font-size: 11px; color: #909399; font-weight: 500; }
/* 星期文字仅移动端列表态显示 */
.wd { display: none; font-size: 11px; color: #909399; }
.cell.weekend .date-num { color: #f56c6c; }
.today-badge { font-size: 9px; color: #fff; background: #409eff; padding: 0 3px; border-radius: 3px; line-height: 12px; }
.chip {
  display: flex;
  align-items: center;
  gap: 3px;
  width: 100%;
  min-width: 0;
  flex: none;
  padding: 0 3px;
  border: 1px solid #e4e7ed;
  border-left: 2px solid #409eff;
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
.cell::-webkit-scrollbar { width: 4px; }
.cell::-webkit-scrollbar-thumb { background: #dcdfe6; border-radius: 2px; }
.chip:hover { box-shadow: 0 1px 3px rgba(64, 158, 255, 0.25); }
.chip .shift-name { font-weight: 700; flex: none; }
.chip .person { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.chip .person.me { font-weight: 700; }
/* 时间默认收起，完整信息见悬停 title */
.chip .time { display: none; }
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
@media (max-width: 1200px) {
  .calendar { gap: 3px; }
  .chip { font-size: 10px; line-height: 14px; }
}
@media (max-width: 768px) {
  /* 平板：不再撑满高度，按内容排布，由页面纵向滚动 */
  .calendar { flex: none; grid-template-rows: auto repeat(6, minmax(56px, auto)); }
  .cell { min-height: 56px; }
  .chip { font-size: 10px; }
}
@media (max-width: 640px) {
  /* 手机：7 列过窄，改为按天竖排的紧凑列表 */
  .calendar { display: block; flex: none; }
  .weekday { display: none; }
  .cell {
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
    min-height: 0;
    margin-bottom: 4px;
    padding: 4px 6px;
    overflow: visible;
  }
  .cell.outside { display: none; }
  .date-row { flex: 0 0 auto; min-width: 54px; margin: 0; gap: 2px; }
  .date-num { font-size: 12px; font-weight: 600; color: #303133; }
  .wd { display: inline; }
  .chip { width: auto; flex: 0 0 auto; padding: 1px 5px; font-size: 11px; }
  .chip .person { flex: 0 0 auto; overflow: visible; }
}
</style>
