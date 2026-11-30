<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'

const rows = ref<{ id: number; action: string; actor_id: number; room_id: number | null; target_type: string | null; target_id: number | null; created_at: string }[]>([])
const action = ref('')

async function load(): Promise<void> {
  rows.value = await api.auditLogs(action.value ? { action: action.value } : {})
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>操作日志</h3>
      <div>
        <el-input v-model="action" placeholder="动作，如 leave.reject" style="width: 220px" clearable />
        <el-button style="margin-left: 8px" @click="load">查询</el-button>
      </div>
    </div>
    <el-table :data="rows" size="small">
      <el-table-column prop="id" label="#" width="70" />
      <el-table-column prop="action" label="动作" width="200" />
      <el-table-column prop="actor_id" label="操作人" width="90" />
      <el-table-column prop="room_id" label="机房" width="80" />
      <el-table-column label="对象">
        <template #default="{ row }">{{ row.target_type ?? '-' }} #{{ row.target_id ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="时间">
        <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
      </el-table-column>
    </el-table>
  </div>
</template>
