<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'

const props = defineProps<{
  visible: boolean
  preselected: RosterItem[]
  candidateItems: RosterItem[]   // all my items in current range
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'submitted'): void
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const tab = ref<'shifts' | 'range'>('shifts')
const leaveType = ref('病假')
const remark = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const selectedIds = ref<number[]>([])

const leaveTypes = ['病假', '事假', '年假', '婚假', '产假', '丧假', '其他']

watch(() => props.visible, (v) => {
  if (v) {
    const existing = new Set<number>(selectedIds.value)
    for (const it of props.preselected) existing.add(it.id)
    selectedIds.value = Array.from(existing)
    remark.value = ''
    leaveType.value = '病假'
    tab.value = 'shifts'
  }
})

function toggle(id: number) {
  if (selectedIds.value.includes(id)) {
    selectedIds.value = selectedIds.value.filter(x => x !== id)
  } else {
    selectedIds.value.push(id)
  }
}

function applyRange() {
  if (!dateFrom.value || !dateTo.value) { ElMessage.warning('请先选日期范围'); return }
  const from = dateFrom.value
  const to = dateTo.value
  const ids = props.candidateItems
    .filter(i => i.duty_date >= from && i.duty_date <= to)
    .map(i => i.id)
  selectedIds.value = ids
  tab.value = 'shifts'
  ElMessage.success(`已展开 ${ids.length} 个班次`)
}

async function submit() {
  if (!selectedIds.value.length) { ElMessage.warning('请先选择班次'); return }
  try {
    await api.createLeave({
      leave_type: leaveType.value,
      reason: remark.value || leaveType.value,
      shift_ids: selectedIds.value,
    })
    ElMessage.success('请假已提交，等待顶班')
    emit('submitted')
  } catch { /* axios interceptor handles errors */ }
}

function findItem(id: number) {
  return props.candidateItems.find(i => i.id === id)
}
</script>

<template>
  <el-dialog v-model="dialogVisible" width="520px" :close-on-click-modal="false">
    <template #header>请假申请</template>

    <el-tabs v-model="tab">
      <el-tab-pane label="🎯 选班次" name="shifts">
        <div v-if="!candidateItems.length" style="font-size:12px;color:#909399;padding:10px 0">当前范围暂无你的排班</div>
        <div v-for="it in candidateItems" :key="it.id"
             style="display:flex;align-items:center;gap:6px;font-size:12px;padding:5px 0;border-bottom:1px solid #f5f5f5;cursor:pointer"
             @click="toggle(it.id)">
          <el-checkbox :model-value="selectedIds.includes(it.id)" @click.stop />
          <span style="flex:1">{{ it.duty_date }} {{ it.shift_name }} · {{ it.start_time }}-{{ it.end_time }}</span>
          <el-tag v-if="it.status === 'leave_pending'" size="small" type="danger">已请假</el-tag>
          <el-tag v-else-if="it.mark !== 'none'" size="small" type="warning">{{ it.mark }}</el-tag>
        </div>
      </el-tab-pane>
      <el-tab-pane label="📅 日期范围" name="range">
        <div style="font-size:12px;color:#606266;margin-bottom:10px">选择起止日期，系统将自动展开区间内所有你的班次：</div>
        <div style="display:flex;gap:6px;align-items:center">
          <el-date-picker v-model="dateFrom" type="date" placeholder="开始日期" value-format="YYYY-MM-DD" size="small" />
          <span>至</span>
          <el-date-picker v-model="dateTo" type="date" placeholder="结束日期" value-format="YYYY-MM-DD" size="small" />
          <el-button size="small" type="primary" :disabled="!dateFrom || !dateTo" @click="applyRange">展开</el-button>
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- Selected chips -->
    <div v-if="selectedIds.length" style="margin-top:12px;padding:8px;background:#f5f7fa;border-radius:4px">
      <div style="font-size:11px;color:#909399;margin-bottom:6px">已选 {{ selectedIds.length }} 个班次</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">
        <el-tag v-for="sid in selectedIds" :key="sid" closable size="small"
                @close="toggle(sid)"
                style="cursor:pointer">
          {{ findItem(sid)?.duty_date }} {{ findItem(sid)?.shift_name }}
        </el-tag>
      </div>
    </div>

    <!-- Leave type -->
    <div style="margin-top:12px;display:flex;align-items:center;gap:8px">
      <span style="font-size:12px;color:#606266;white-space:nowrap">请假类型：</span>
      <el-radio-group v-model="leaveType" size="small">
        <el-radio-button v-for="t in leaveTypes" :key="t" :value="t">{{ t }}</el-radio-button>
      </el-radio-group>
    </div>

    <!-- Remark -->
    <el-input v-model="remark" type="textarea" :rows="2" placeholder="备注（选填）" style="margin-top:10px" />

    <el-alert type="warning" :closable="false" show-icon style="margin-top:10px">
      ℹ️ 提交后进入"等待顶班"状态，主任将为这些班次分配顶班人员。
    </el-alert>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="danger" :disabled="!selectedIds.length" @click="submit">提交请假</el-button>
    </template>
  </el-dialog>
</template>
