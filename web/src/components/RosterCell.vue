<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'
import type { HolidayInfo } from '@/composables/useHolidays'
import { cornerMark, groupByShiftDef, groupHasMe, groupHasPendingLeave } from '@/utils/roster'
import { hm } from '@/utils/time'

const props = defineProps<{
  day: dayjs.Dayjs
  items: RosterItem[]
  myId: number
  monthStart: dayjs.Dayjs
  highlightedKeys: Set<string>
  holiday?: HolidayInfo
}>()

const emit = defineEmits<{
  (e: 'shift-click', group: { items: RosterItem[]; shiftDefId: number; originalEvent?: MouseEvent }): void
}>()

const isToday = computed(() => props.day.isSame(dayjs(), 'day'))
const isOutside = computed(() => props.day.month() !== props.monthStart.month())
const isWeekend = computed(() => {
  const d = props.day.day()
  return d === 0 || d === 6
})

/** 按 shift_def_id 聚合，再按 start_time 排序 */
const groups = computed(() => groupByShiftDef(props.items))

/** 这个 group 里是否有我 */
function hasMe(group: RosterItem[]): boolean {
  return groupHasMe(group, props.myId)
}

/** chip 的 tooltip：班次名 + 时间 */
function chipTitle(group: RosterItem[]): string {
  const time = `${group[0].shift_name} ${hm(group[0].start_time)}-${group[0].end_time <= group[0].start_time ? '次日' : ''}${hm(group[0].end_time)}`
  return groupHasPendingLeave(group) ? `${time} · 请假待审批` : time
}

/** chip 样式对象 */
function chipStyle(group: RosterItem[]): Record<string, string> {
  const c = group[0].color
  return {
    background: c + '22',          // 13% opacity
    borderLeft: `3px solid ${c}`,
    color: c,
  }
}

function onChipClick(group: RosterItem[], e?: MouseEvent): void {
  // 跨月日期仅作展示，不响应操作，避免误点到上/下月的班次
  if (isOutside.value) return
  emit('shift-click', { items: group, shiftDefId: group[0].shift_def_id, originalEvent: e })
}
</script>

<template>
  <div class="cell" :class="{
    outside: isOutside,
    today: isToday,
    weekend: isWeekend,
  }" :data-date="day.format('YYYY-MM-DD')">
    <div class="date-row">
      <span class="date-num" :class="{ 'is-holiday': holiday?.type === 'holiday' }">{{ day.date() }}</span>
      <span v-if="holiday" class="day-tag"
            :class="holiday.type === 'holiday' ? 'off' : 'work'"
            :title="holiday.type === 'holiday' ? holiday.name : `调休上班 · ${holiday.name}`">
        {{ holiday.type === 'holiday' ? '休' : '班' }}
      </span>
      <span v-if="isToday" class="today-badge">今天</span>
    </div>

    <div v-for="group in groups" :key="group[0].shift_def_id"
         class="chip" :class="{
           mine: hasMe(group),
           locked: isOutside,
           'leave-pending': groupHasPendingLeave(group),
           highlighted: highlightedKeys.has(day.format('YYYY-MM-DD') + '-' + group[0].shift_def_id),
         }"
         :style="chipStyle(group)"
         :title="isOutside ? '非本月，仅展示' : chipTitle(group)"
         @click="onChipClick(group, $event)">
      <span v-if="cornerMark(group)" class="corner">{{ cornerMark(group) }}</span>
      <span class="shift-name">{{ group[0].shift_name }}</span>
      <span class="persons">
        <template v-for="(p, idx) in group" :key="p.id">
          <b v-if="p.actual_person_id === myId">{{ p.person_name }}</b>
          <span v-else>{{ p.person_name }}</span>
          <span v-if="idx < group.length - 1"> · </span>
        </template>
      </span>
    </div>
  </div>
</template>

<style scoped>
.cell {
  min-height: 92px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}

.cell.outside {
  opacity: 0.45;
}

.cell.today {
  border-color: #409eff;
}

.date-row {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 2px;
}

.date-num {
  font-size: 12px;
  color: #909399;
  font-weight: 500;
}

.cell.weekend .date-num {
  color: #f56c6c;
}

.date-num.is-holiday {
  color: #f56c6c;
  font-weight: 700;
}

.day-tag {
  font-size: 9px;
  line-height: 13px;
  padding: 0 3px;
  border-radius: 3px;
  border: 1px solid transparent;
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
}

.chip {
  position: relative;
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  line-height: 16px;
  padding: 2px 6px;
  border-radius: 4px;
  cursor: pointer;
  overflow: hidden;
  transition: transform 0.1s, box-shadow 0.15s;
}

.chip:hover {
  transform: translateY(-1px);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1);
}

.chip.mine {
  outline: 1.5px dashed currentColor;
}

.chip.locked {
  pointer-events: none;
  cursor: default;
}

.chip.leave-pending {
  outline: 1px dashed #c0c4cc;
}

.chip.leave-pending .corner {
  color: #909399;
}

.chip.highlighted {
  outline: 2px solid #e6a23c;
  outline-offset: 1px;
  box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25);
  animation: pulse-hl 1.4s ease-in-out infinite;
}

@keyframes pulse-hl {
  0%, 100% { box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25); }
  50% { box-shadow: 0 0 0 4px rgba(230, 162, 60, 0.45); }
}

.shift-name {
  font-weight: 700;
  flex-shrink: 0;
}

.persons {
  color: #303133;
  font-weight: 400;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.corner {
  position: absolute;
  top: 0;
  right: 3px;
  font-size: 10px;
  line-height: 14px;
  opacity: 0.8;
}

@media (max-width: 768px) {
  .cell {
    min-height: 64px;
  }
  .chip {
    font-size: 10px;
    padding: 1px 4px;
  }
  .date-num {
    font-size: 11px;
  }
}
</style>
