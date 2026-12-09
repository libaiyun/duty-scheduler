<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOption, LeaveOut, LeavePick } from '@/api/types'
import LeaveDrawer from '@/components/LeaveDrawer.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const dialogVisible = ref(false)
const loading = ref(false)

const leaveSelected = ref<LeavePick[]>([])
const leaveAvailable = ref<LeaveOption[]>([])
const leaveSkipped = ref<LeaveOption[]>([])
const leaveOptionsLoading = ref(false)
const leaveSubmitting = ref(false)
const leaveRangeFrom = ref('')
const leaveRangeTo = ref('')
let leaveReqSeq = 0

function goLeaveApply() {
  router.push({ name: 'leave-apply', query: { month: dayjs().format('YYYY-MM') } })
}

const statusLabel: Record<string, string> = {
  pending: '待审批', awaiting_coverage: '待顶班', approved: '已生效',
  rejected: '已驳回', withdrawn: '已撤回', voided: '已作废',
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

async function fetchLeaveOptions(from: string, to: string) {
  const seq = ++leaveReqSeq
  leaveOptionsLoading.value = true
  try {
    const res = await api.leaveOptions(from, to)
    if (seq !== leaveReqSeq) return
    leaveAvailable.value = res.available
    leaveSkipped.value = res.skipped
  } finally {
    if (seq === leaveReqSeq) leaveOptionsLoading.value = false
  }
}

async function openDialog() {
  leaveRangeFrom.value = dayjs().format('YYYY-MM-DD')
  leaveRangeTo.value = dayjs().add(90, 'day').format('YYYY-MM-DD')
  dialogVisible.value = true
  await fetchLeaveOptions(leaveRangeFrom.value, leaveRangeTo.value)
}

watch(dialogVisible, (v) => {
  if (!v) {
    leaveReqSeq++
    leaveSelected.value = []
    leaveAvailable.value = []
    leaveSkipped.value = []
  }
})

function toggleLeavePick(pick: LeavePick) {
  const idx = leaveSelected.value.findIndex(p => p.duty_shift_id === pick.duty_shift_id)
  if (idx >= 0) leaveSelected.value.splice(idx, 1)
  else leaveSelected.value.push(pick)
}

async function submitLeave(payload: { leaveType: string; reason: string }) {
  if (!leaveSelected.value.length || leaveSubmitting.value) return
  leaveSubmitting.value = true
  try {
    await api.createLeave({
      leave_type: payload.leaveType,
      reason: payload.reason || payload.leaveType,
      shift_ids: leaveSelected.value.map(p => p.duty_shift_id),
    })
    ElMessage.success('请假已提交，等待顶班')
    dialogVisible.value = false
    leaveSelected.value = []
    await load()
  } finally {
    leaveSubmitting.value = false
  }
}

async function withdraw(row: LeaveOut): Promise<void> {
  await api.withdrawLeave(row.id)
  ElMessage.success('已提交撤回')
  await load()
}

function shiftText(row: LeaveOut): string {
  return row.items.map((i) => `${i.duty_date} ${i.shift_name}`).join('、')
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <h3>我的请假</h3>
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="goLeaveApply">发起请假</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="date_from" label="开始" width="110" />
      <el-table-column prop="date_to" label="结束" width="110" />
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column label="班次">
        <template #default="{ row }">
          {{ shiftText(row) }}
        </template>
      </el-table-column>
      <el-table-column prop="reason" label="原因" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'approved' ? 'success' : row.status === 'rejected' ? 'danger' : 'warning'">
            {{ statusLabel[row.status] ?? row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="['pending', 'awaiting_coverage', 'approved'].includes(row.status) && row.person_id === auth.user?.id"
                     text type="primary" @click="withdraw(row)">撤回</el-button>
        </template>
      </el-table-column>
    </el-table>

    <LeaveDrawer
      v-model:visible="dialogVisible"
      :selected="leaveSelected"
      :available="leaveAvailable"
      :skipped="leaveSkipped"
      :loading="leaveOptionsLoading"
      :submitting="leaveSubmitting"
      :range-from="leaveRangeFrom"
      :range-to="leaveRangeTo"
      @toggle="toggleLeavePick"
      @query="(range) => fetchLeaveOptions(range.from, range.to)"
      @submit="submitLeave"
    />
  </div>
</template>
