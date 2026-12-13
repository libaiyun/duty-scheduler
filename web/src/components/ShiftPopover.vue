<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'
import { hm } from '@/utils/time'

export type ShiftAction =
  | { kind: 'swap' }
  | { kind: 'substitute' }
  | { kind: 'leave' }

const props = defineProps<{
  visible: boolean
  items: RosterItem[]
  myId: number
  canRequestLeave: boolean
  style?: Record<string, string>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'action', action: ShiftAction): void
}>()

const first = computed(() => props.items[0])

const formattedDate = computed(() => {
  if (!first.value) return ''
  return dayjs(first.value.duty_date).format('YYYY-MM-DD ddd')
})

/** 班次是否已结束（过去的班不再允许换班/代班/请假） */
const isPast = computed(() => {
  if (!first.value) return false
  const f = first.value
  let end = dayjs(`${f.duty_date} ${f.end_time}`)
  if (f.end_time <= f.start_time) end = end.add(1, 'day')
  return end.isBefore(dayjs())
})

/** 换班/代班/请假都作用于本人原值班且当前仍实际值班、且未结束的班次 */
const hasMyActiveSlot = computed(() =>
  !isPast.value &&
  props.items.some((item) => item.original_person_id === props.myId && item.actual_person_id === props.myId),
)

const markLabel: Record<string, string> = {
  none: '',
  swap: '换班中',
  cover: '顶班中',
  substitute: '代班中',
}

/** 该班次存在活动请假（待审批/待顶班/已生效）时锁定变更入口 */
const leaveBlocked = computed(() => props.items.some((i) => !!i.leave_status))

function actionKind(item: RosterItem): string {
  if (item.leave_status === 'withdraw_pending') return '撤回处理中'
  if (item.leave_status === 'pending') return '请假待审批'
  if (item.leave_status) return '请假中'
  if (item.status === 'leave_pending') return '请假中'
  if (item.mark !== 'none') return markLabel[item.mark]
  return ''
}

const actions = computed(() => {
  const list: { kind: ShiftAction['kind']; label: string; icon: string }[] = []
  if (hasMyActiveSlot.value) {
    list.push({ kind: 'swap', label: '发起换班', icon: '🔄' })
    list.push({ kind: 'substitute', label: '找人代班', icon: '↗' })
  }
  if (props.canRequestLeave && hasMyActiveSlot.value && !leaveBlocked.value) {
    list.push({ kind: 'leave', label: '请假', icon: '💼' })
  }
  return list
})

function onAction(kind: ShiftAction['kind']): void {
  emit('action', { kind })
  emit('close')
}
</script>

<template>
  <div v-if="visible && first" class="shift-popover" :style="style">
    <div class="date-row">{{ formattedDate }}</div>

    <div class="shift-header" :style="{ borderLeftColor: first.color }">
      <span class="shift-name">{{ first.shift_name }}</span>
      <span class="shift-time">{{ hm(first.start_time) }}-{{ first.end_time <= first.start_time ? '次日' : '' }}{{ hm(first.end_time) }}</span>
    </div>

    <div class="section">
      <div class="section-title">值班人员</div>
      <div v-for="p in items" :key="p.id" class="person-row">
        <span class="person-dot">•</span>
        <span class="person-name">{{ p.person_name }}</span>
        <span v-if="p.actual_person_id === myId" class="me-tag">(我)</span>
        <span v-if="actionKind(p)" class="status-tag"
              :class="{ leave: p.status === 'leave_pending' || p.leave_status, pending: p.leave_status === 'pending' }">
          {{ actionKind(p) }}
        </span>
        <span v-if="p.mark !== 'none' && p.original_person_name && p.original_person_name !== p.person_name" class="sub-info">
          原 {{ p.original_person_name }}
        </span>
      </div>
    </div>

    <div class="divider" />

    <div v-if="actions.length" class="actions">
      <button v-for="a in actions" :key="a.kind" class="action-btn" :disabled="leaveBlocked"
              :title="leaveBlocked ? '该班次有请假待审批/处理中，暂不可变更' : ''"
              @click="onAction(a.kind)">
        <span class="action-icon">{{ a.icon }}</span>
        <span class="action-label">{{ a.label }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.shift-popover {
  min-width: 260px;
  max-width: 320px;
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  padding: 12px;
  z-index: 2000;
  font-size: 13px;
  color: #303133;
}

.date-row {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}

.shift-header {
  border-left: 3px solid #409eff;
  padding: 6px 10px;
  background: #f5f7fa;
  border-radius: 0 4px 4px 0;
  margin-bottom: 12px;
}

.shift-name {
  font-weight: 600;
  font-size: 14px;
  margin-right: 8px;
}

.shift-time {
  font-size: 12px;
  color: #606266;
}

.section {
  margin-bottom: 8px;
}

.section-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 6px;
}

.person-row {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px 0;
  font-size: 13px;
}

.person-dot {
  color: #c0c4cc;
}

.person-name {
  font-weight: 500;
}

.me-tag {
  color: #67c23a;
  font-size: 12px;
}

.status-tag {
  font-size: 11px;
  background: #fdf6ec;
  color: #e6a23c;
  border-radius: 3px;
  padding: 0 4px;
  line-height: 16px;
}

.status-tag.leave {
  background: #fef0f0;
  color: #f56c6c;
}

.status-tag.pending {
  background: #f4f4f5;
  color: #909399;
}

.sub-info {
  font-size: 11px;
  color: #909399;
}

.divider {
  height: 1px;
  background: #ebeef5;
  margin: 10px 0;
}

.actions {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.action-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 10px;
  background: transparent;
  border: none;
  border-radius: 4px;
  font-size: 13px;
  color: #303133;
  cursor: pointer;
  text-align: left;
  transition: background 0.15s;
}

.action-btn:hover {
  background: #f5f7fa;
}

.action-btn:active {
  background: #ecf5ff;
}

.action-btn:disabled {
  color: #c0c4cc;
  cursor: not-allowed;
  background: transparent;
}

.action-icon {
  font-size: 14px;
  width: 20px;
  text-align: center;
}

.action-label {
  flex: 1;
}
</style>
