<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import { hm } from '@/utils/time'

const props = defineProps<{ visible: boolean }>()
const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'resolved'): void
}>()

const visibleProxy = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const conflicts = ref<RosterItem[]>([])
const loading = ref(false)
const resolvingId = ref<number | null>(null)

async function load() {
  loading.value = true
  try {
    conflicts.value = await api.rosterConflicts()
  } finally {
    loading.value = false
  }
}

watch(
  () => props.visible,
  (v) => {
    if (v) load()
  },
)

function fmtDate(d: string): string {
  return dayjs(d).format('MM-DD ddd')
}
function fmtTime(it: RosterItem): string {
  return `${hm(it.start_time)}-${it.end_time <= it.start_time ? '次日' : ''}${hm(it.end_time)}`
}

async function resolveOne(it: RosterItem, action: 'keep' | 'apply') {
  if (action === 'apply') {
    try {
      await ElMessageBox.confirm('将按模板重新分配当天人员，可能影响该天其他班次。确认重排？', '按模板重排', {
        type: 'warning',
        confirmButtonText: '确认重排',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
  }
  resolvingId.value = it.id
  try {
    await api.resolveConflict(it.id, action)
    conflicts.value = conflicts.value.filter((c) => c.id !== it.id)
    ElMessage.success(action === 'keep' ? '已保留原班' : '已按模板重排')
    emit('resolved')
  } catch {
    /* axios 拦截器统一提示 */
  } finally {
    resolvingId.value = null
  }
}
</script>

<template>
  <el-dialog v-model="visibleProxy" title="⚠ 排班冲突处理" width="560px">
    <div v-loading="loading">
      <el-empty v-if="!loading && conflicts.length === 0" description="没有待处理冲突" />
      <div v-for="it in conflicts" :key="it.id" class="conflict-row">
        <div class="info">
          <div class="line1">
            <span class="date">{{ fmtDate(it.duty_date) }}</span>
            <span class="shift">{{ it.shift_name }}</span>
            <span class="time">{{ fmtTime(it) }}</span>
            <span class="person">{{ it.person_name }}</span>
          </div>
          <div v-if="it.conflict_reason" class="reason">{{ it.conflict_reason }}</div>
        </div>
        <div class="ops">
          <el-button size="small" :loading="resolvingId === it.id" @click="resolveOne(it, 'keep')">保留原班</el-button>
          <el-button size="small" type="warning" :loading="resolvingId === it.id" @click="resolveOne(it, 'apply')">按模板重排</el-button>
        </div>
      </div>
    </div>
  </el-dialog>
</template>

<style scoped>
.conflict-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid #f2f6fc;
}
.info {
  flex: 1;
  min-width: 0;
}
.line1 {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
  font-size: 13px;
  color: #303133;
}
.date {
  color: #909399;
}
.shift {
  font-weight: 600;
}
.time {
  color: #606266;
  font-size: 12px;
}
.person {
  color: #606266;
}
.reason {
  margin-top: 4px;
  font-size: 12px;
  color: #f56c6c;
}
.ops {
  flex-shrink: 0;
  display: flex;
  gap: 6px;
}
</style>
