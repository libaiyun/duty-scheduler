<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'
import type { HolidayInfo } from '@/composables/useHolidays'
import { cornerMark, groupByShiftDef, groupHasMe, groupHasPendingLeave } from '@/utils/roster'
import { hm } from '@/utils/time'

const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  highlightDate?: string
  holidays?: Record<string, HolidayInfo>
}>()

const emit = defineEmits<{
  (e: 'shift-click', group: { items: RosterItem[]; shiftDefId: number; dutyDate: string; originalEvent?: MouseEvent }): void
}>()

const WEEK = ['日', '一', '二', '三', '四', '五', '六']

const monthStart = computed(() => dayjs(props.month + '-01'))
const today = dayjs()

/** 只渲染当月日期，天然规避跨月误点 */
const days = computed(() =>
  Array.from({ length: monthStart.value.daysInMonth() }, (_, i) => monthStart.value.add(i, 'day')),
)

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items.filter((i) => i.duty_date === key)
}

function holidayOf(day: dayjs.Dayjs): HolidayInfo | undefined {
  return props.holidays?.[day.format('YYYY-MM-DD')]
}

function timeText(group: RosterItem[]): string {
  const g = group[0]
  return `${hm(g.start_time)}-${g.end_time <= g.start_time ? '次日' : ''}${hm(g.end_time)}`
}

function onChip(day: dayjs.Dayjs, group: RosterItem[], e: MouseEvent): void {
  emit('shift-click', {
    items: group,
    shiftDefId: group[0].shift_def_id,
    dutyDate: day.format('YYYY-MM-DD'),
    originalEvent: e,
  })
}
</script>

<template>
  <div class="day-list">
    <div
      v-for="day in days"
      :key="day.format('YYYY-MM-DD')"
      class="day-row"
      :data-date="day.format('YYYY-MM-DD')"
      :class="{
        today: day.isSame(today, 'day'),
        weekend: day.day() === 0 || day.day() === 6,
        idle: !itemsOf(day).length,
        flash: highlightDate === day.format('YYYY-MM-DD'),
      }"
    >
      <div class="day-head">
        <span class="d-num" :class="{ 'is-holiday': holidayOf(day)?.type === 'holiday' }">{{ day.date() }}</span>
        <span class="d-wk">周{{ WEEK[day.day()] }}</span>
        <span v-if="holidayOf(day)" class="day-tag"
              :class="holidayOf(day)?.type === 'holiday' ? 'off' : 'work'"
              :title="holidayOf(day)?.type === 'holiday' ? holidayOf(day)?.name : `调休上班 · ${holidayOf(day)?.name}`">
          {{ holidayOf(day)?.type === 'holiday' ? '休' : '班' }}
        </span>
        <span v-if="day.isSame(today, 'day')" class="today-badge">今天</span>
      </div>

      <div class="day-body">
        <div
          v-for="group in groupByShiftDef(itemsOf(day))"
          :key="group[0].shift_def_id"
          class="block"
          :style="{ borderLeftColor: group[0].color }"
          @click="onChip(day, group, $event)"
        >
          <div class="b-top">
            <span class="b-name">{{ group[0].shift_name }}</span>
            <span class="b-time">{{ timeText(group) }}</span>
            <span v-if="cornerMark(group)" class="b-mark"
                  :class="{ pending: groupHasPendingLeave(group) }">{{ cornerMark(group) }}</span>
          </div>
          <div class="b-persons">
            <template v-for="(p, idx) in group" :key="p.id">
              <b v-if="p.actual_person_id === myId">{{ p.person_name }}</b>
              <span v-else>{{ p.person_name }}</span>
              <span v-if="idx < group.length - 1"> · </span>
            </template>
          </div>
        </div>
        <div v-if="!itemsOf(day).length" class="none">无排班</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.day-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.day-row {
  display: flex;
  gap: 10px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px 10px;
}
.day-row.today {
  border-color: #409eff;
  box-shadow: 0 0 0 1px rgba(64, 158, 255, 0.2);
}
.day-row.idle {
  background: #fafafa;
}
.day-row.flash {
  border-color: #e6a23c;
  animation: pulse-flash 1.4s ease-in-out infinite;
}
@keyframes pulse-flash {
  0%, 100% { box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25); }
  50% { box-shadow: 0 0 0 4px rgba(230, 162, 60, 0.45); }
}
.day-head {
  width: 66px;
  flex-shrink: 0;
  display: flex;
  align-items: baseline;
  gap: 4px;
  padding-top: 1px;
}
.d-num {
  font-size: 17px;
  font-weight: 600;
  color: #303133;
}
.day-row.weekend .d-num {
  color: #f56c6c;
}
.d-wk {
  font-size: 11px;
  color: #909399;
}

.d-num.is-holiday {
  color: #f56c6c;
}

.day-tag {
  font-size: 9px;
  line-height: 13px;
  padding: 0 3px;
  border-radius: 3px;
  border: 1px solid transparent;
  align-self: center;
}

.day-tag.off {
  color: #f56c6c;
  background: #fef0f0;
  border-color: #fbc4c4;
}

.day-tag.work {
  color: #409eff;
  background: #ecf5ff;
  border-color: #b3d8ff;
}
.today-badge {
  font-size: 10px;
  color: #fff;
  background: #409eff;
  padding: 0 4px;
  border-radius: 3px;
  line-height: 14px;
  align-self: center;
}
.day-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.block {
  border-left: 3px solid #409eff;
  background: #f5f7fa;
  border-radius: 0 4px 4px 0;
  padding: 4px 8px;
  cursor: pointer;
}
.block:active {
  background: #ecf5ff;
}
.b-top {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.b-name {
  font-weight: 700;
  color: #303133;
}
.b-time {
  font-size: 11px;
  color: #909399;
}
.b-mark {
  font-size: 11px;
  color: #e6a23c;
  margin-left: auto;
}
.b-mark.pending {
  color: #909399;
}
.b-persons {
  font-size: 12px;
  color: #606266;
  line-height: 1.55;
  word-break: break-word;
}
.b-persons b {
  color: #409eff;
}
.none {
  font-size: 12px;
  color: #c0c4cc;
}
</style>
