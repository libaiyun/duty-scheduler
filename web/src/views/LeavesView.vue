<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)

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
  </div>
</template>
