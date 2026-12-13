<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)

function fmt(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

function goApply(): void {
  router.push({ name: 'leave-apply', query: { month: dayjs().format('YYYY-MM') } })
}

function open(row: LeaveOut): void {
  router.push({ name: 'leave-detail', params: { id: row.id } })
}

async function withdraw(row: LeaveOut): Promise<void> {
  if (row.status === 'pending') {
    await ElMessageBox.confirm('确认撤回该请假？', '撤回请假')
    await api.withdrawLeave(row.id)
    ElMessage.success('已撤回')
  } else {
    await ElMessageBox.confirm('撤回需主任同意，确认提交撤回申请？', '申请撤回')
    await api.withdrawLeave(row.id)
    ElMessage.success('撤回申请已提交')
  }
  await load()
}

async function cancelWithdraw(row: LeaveOut): Promise<void> {
  await api.cancelWithdrawLeave(row.id)
  ElMessage.success('已撤销撤回申请')
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="page-title">
      <h3>我的请假</h3>
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="goApply">发起请假</el-button>
    </div>
    <el-alert v-if="auth.isDirector" type="info" :closable="false" show-icon
              title="主任可见本机房全部请假，审批请前往审批台" class="notice" />
    <el-table :data="rows" @row-click="open">
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column label="起止" width="200">
        <template #default="{ row }">{{ row.date_from }} ~ {{ row.date_to }}</template>
      </el-table-column>
      <el-table-column label="班次进度" width="120">
        <template #default="{ row }">已顶班 {{ row.covered_shifts }}/{{ row.total_shifts }}</template>
      </el-table-column>
      <el-table-column label="状态" width="130">
        <template #default="{ row }">
          <el-tag :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="提交时间" width="160">
        <template #default="{ row }">{{ fmt(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150">
        <template #default="{ row }">
          <el-button v-if="['pending', 'awaiting_coverage', 'approved'].includes(row.status)
                           && row.person_id === auth.user?.id"
                     text type="primary" @click.stop="withdraw(row)">
            {{ row.status === 'pending' ? '撤回' : '申请撤回' }}
          </el-button>
          <el-button v-else-if="row.status === 'withdraw_pending' && row.person_id === auth.user?.id"
                     text type="warning" @click.stop="cancelWithdraw(row)">撤销撤回申请</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.notice { margin-bottom: 12px; }
.page :deep(.el-table__row) { cursor: pointer; }
</style>
