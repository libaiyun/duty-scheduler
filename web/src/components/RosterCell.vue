<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = withDefaults(defineProps<{
  day: dayjs.Dayjs
  items: RosterItem[]
  myId: number
  monthStart: dayjs.Dayjs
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
  (e: 'shift-click', group: { items: RosterItem[]; shiftDefId: number; originalEvent?: MouseEvent }): void
}>()

const isToday = computed(() => props.day.isSame(dayjs(), 'day'))
const isOutside = computed(() => props.day.month() !== props.monthStart.month())
const isWeekend = computed(() => {
  const d = props.day.day()
  return d === 0 || d === 6
})

/** 按 shift_def_id 聚合，再按 start_time 排序 */
const groups = computed(() => {
  const map = new Map<number, RosterItem[]>()
  for (const it of props.items) {
    if (!map.has(it.shift_def_id)) map.set(it.shift_def_id, [])
    map.get(it.shift_def_id)!.push(it)
  }
  return Array.from(map.values()).sort((a, b) =>
    a[0].start_time.localeCompare(b[0].start_time),
  )
})

/** 这个 group 里是否有我 */
function hasMe(group: RosterItem[]): boolean {
  return group.some((p) => p.actual_person_id === props.myId)
}

/** 该 group 中属于本人原值班的条目 */
function myItemsOf(group: RosterItem[]): RosterItem[] {
  return group.filter((p) => p.original_person_id === props.myId)
}

/** 该 group 是否已加入请假清单 */
function isLeaveSelected(group: RosterItem[]): boolean {
  if (!props.leaveMode) return false
  return myItemsOf(group).some((p) => props.leaveSelectedIds.has(p.id))
}

/** 该 group 中本人班次是否全部不可请，返回原因 */
function leaveDisabledReason(group: RosterItem[]): string {
  if (!props.leaveMode) return ''
  const mine = myItemsOf(group)
  if (!mine.length) return ''
  const disabled = mine.filter((p) => props.leaveDisabled.has(p.id))
  if (disabled.length !== mine.length) return ''
  return props.leaveDisabled.get(disabled[0].id) ?? ''
}

/** chip 的 tooltip：请假模式下追加不可请原因 */
function chipTitle(group: RosterItem[]): string {
  const time = `${group[0].shift_name} ${group[0].start_time}-${group[0].end_time <= group[0].start_time ? '次日' : ''}${group[0].end_time}`
  const reason = leaveDisabledReason(group)
  return reason ? `${time}（${reason}）` : time
}

/** 状态角标 */
function cornerMark(group: RosterItem[]): string {
  if (group.some((p) => p.status === 'conflict')) return '⚠'
  if (group.some((p) => p.status === 'leave_pending')) return '假'
  if (group.some((p) => p.mark === 'swap')) return '↔'
  if (group.some((p) => p.mark === 'cover')) return '↑'
  if (group.some((p) => p.mark === 'substitute')) return '→'
  return ''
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
  emit('shift-click', { items: group, shiftDefId: group[0].shift_def_id, originalEvent: e })
}
</script>

<template>
  <div class="cell" :class="{
    outside: isOutside,
    today: isToday,
    weekend: isWeekend,
  }">
    <div class="date-row">
      <span class="date-num">{{ day.date() }}</span>
      <span v-if="isToday" class="today-badge">今天</span>
    </div>

    <div v-for="group in groups" :key="group[0].shift_def_id"
         class="chip" :class="{
           mine: hasMe(group),
           highlighted: highlightedKeys.has(day.format('YYYY-MM-DD') + '-' + group[0].shift_def_id),
           'leave-selected': isLeaveSelected(group),
           'leave-disabled': !!leaveDisabledReason(group),
         }"
         :style="chipStyle(group)"
         :title="chipTitle(group)"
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

.chip.highlighted {
  outline: 2px solid #e6a23c;
  outline-offset: 1px;
  box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25);
  animation: pulse-hl 1.4s ease-in-out infinite;
}

.chip.leave-selected {
  outline: 2px solid #e6a23c;
  outline-offset: 1px;
  box-shadow: 0 0 0 2px rgba(230, 162, 60, 0.25);
}

.chip.leave-disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.chip.leave-disabled:hover {
  transform: none;
  box-shadow: none;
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
