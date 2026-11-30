<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { CoverageOut, LeaveOut, ShiftCandidates } from '@/api/types'

const leaves = ref<LeaveOut[]>([])
const active = ref<LeaveOut | null>(null)
const candidates = ref<ShiftCandidates[]>([])
const coverages = ref<CoverageOut[]>([])
const chosen = ref<Record<number, number | null>>({})
const loading = ref(false)

async function load(): Promise<void> {
  loading.value = true
  try {
    leaves.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

async function open(leave: LeaveOut): Promise<void> {
  active.value = leave
  chosen.value = {}
  candidates.value = await api.coverageCandidates(leave.id)
  coverages.value = await api.leaveCoverages(leave.id)
}

async function assign(): Promise<void> {
  if (!active.value) return
  const assignments = Object.entries(chosen.value)
    .filter(([, personId]) => personId !== null)
    .map(([shiftId, personId]) => ({ duty_shift_id: Number(shiftId), assignee_id: personId as number }))
  if (!assignments.length) {
    ElMessage.warning('请先为班次选择顶班人')
    return
  }
  const result = await api.batchAssign(active.value.id, assignments)
  if (result.failed.length) {
    ElMessage.warning(`部分失败：${result.failed.map((f) => f.reason).join('；')}`)
  } else {
    ElMessage.success('顶班任务已下发，等待确认')
  }
  await load()
  await open(active.value)
}

async function reject(leave: LeaveOut): Promise<void> {
  await ElMessageBox.confirm('确认驳回该请假？', '驳回请假')
  await api.rejectLeave(leave.id)
  ElMessage.success('已驳回')
  await load()
}

async function voidLeave(leave: LeaveOut): Promise<void> {
  await ElMessageBox.confirm('作废后未开始班次将回退，确认操作？', '作废请假')
  await api.voidLeave(leave.id)
  ElMessage.success('已作废')
  await load()
}

async function force(coverageId: number): Promise<void> {
  await api.forceCoverage(coverageId)
  ElMessage.success('已强制生效')
  await open(active.value!)
}

async function revoke(coverageId: number): Promise<void> {
  await api.revokeCoverage(coverageId)
  ElMessage.success('已撤销顶班')
  await open(active.value!)
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title"><h3>审批与顶班</h3></div>
    <el-table :data="leaves">
      <el-table-column prop="id" label="单号" width="70" />
      <el-table-column prop="date_from" label="开始" width="110" />
      <el-table-column prop="date_to" label="结束" width="110" />
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column prop="reason" label="原因" />
      <el-table-column prop="status" label="状态" width="110" />
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" text type="danger" @click="reject(row)">驳回</el-button>
          <el-button text type="primary" @click="open(row)">顶班指派</el-button>
          <el-button v-if="['awaiting_coverage', 'approved'].includes(row.status)"
                     text type="warning" @click="voidLeave(row)">作废</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer :model-value="!!active" :title="`顶班指派 · 请假单 #${active?.id}`" size="620px"
               @update:model-value="active = null">
      <div v-for="shift in candidates" :key="shift.duty_shift_id" class="shift-block">
        <div class="shift-head">
          <b>{{ shift.duty_date }} {{ shift.shift_name }}</b>
          <el-select v-model="chosen[shift.duty_shift_id]" placeholder="选择顶班人" size="small" style="width: 200px">
            <el-option v-for="c in shift.candidates" :key="c.person_id"
                       :label="`${c.name}（30天顶班${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
                       :value="c.person_id" :disabled="c.conflict" />
          </el-select>
        </div>
      </div>
      <el-empty v-if="!candidates.length" description="没有待指派的班次" />
      <div class="drawer-footer">
        <el-button type="primary" @click="assign">批量指派</el-button>
      </div>

      <el-divider>已下发的顶班任务</el-divider>
      <el-table :data="coverages" size="small">
        <el-table-column prop="id" label="#" width="60" />
        <el-table-column prop="duty_shift_id" label="班次" width="80" />
        <el-table-column prop="assignee_id" label="顶班人" width="90" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column label="操作">
          <template #default="{ row }">
            <el-button v-if="row.status === 'pending'" text type="warning" @click="force(row.id)">强制生效</el-button>
            <el-button v-if="row.status === 'effective'" text type="danger" @click="revoke(row.id)">撤销</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>

<style scoped>
.shift-block { border-bottom: 1px dashed #ebeef5; padding: 10px 0; }
.shift-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.drawer-footer { margin-top: 16px; text-align: right; }
</style>
