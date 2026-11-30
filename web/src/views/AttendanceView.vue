<script setup lang="ts">
import dayjs from 'dayjs'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { AttendanceOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const month = ref(dayjs().format('YYYY-MM'))
const data = ref<AttendanceOut | null>(null)
const loading = ref(false)
const rooms = ref<{ id: number; name: string }[]>([])
const roomId = ref<number | undefined>(undefined)
const detail = ref<{ name: string; items: { duty_date: string; shift_name: string; kind: string }[] } | null>(null)

const kindLabel: Record<string, string> = { duty: '值班', cover: '顶班', substitute: '代班', leave: '请假' }

async function load(): Promise<void> {
  loading.value = true
  try {
    const [year, m] = month.value.split('-').map(Number)
    data.value = await api.attendanceMonthly(year, m, roomId.value)
  } finally {
    loading.value = false
  }
}

async function openDetail(personId: number, name: string): Promise<void> {
  const [year, m] = month.value.split('-').map(Number)
  const res = await api.attendancePerson(personId, year, m)
  detail.value = { name, items: res.items }
}

onMounted(async () => {
  if (auth.isAdmin) {
    rooms.value = await api.rooms()
    roomId.value = rooms.value[0]?.id
  }
  await load()
})
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <h3>月度考勤</h3>
      <div>
        <el-select v-if="auth.isAdmin" v-model="roomId" placeholder="选择机房" style="width: 160px; margin-right: 8px" @change="load">
          <el-option v-for="r in rooms" :key="r.id" :label="r.name" :value="r.id" />
        </el-select>
        <el-date-picker v-model="month" type="month" value-format="YYYY-MM" :clearable="false" @change="load" />
      </div>
    </div>

    <el-table :data="data?.rows ?? []" border size="small">
      <el-table-column prop="name" label="姓名" width="100" fixed />
      <el-table-column prop="role" label="角色" width="90" />
      <el-table-column v-for="col in data?.columns ?? []" :key="col.id" :label="col.name" width="80" align="center">
        <template #default="{ row }">{{ row.duty_counts[String(col.id)] ?? 0 }}</template>
      </el-table-column>
      <el-table-column prop="total_duty" label="值班合计" width="90" align="center" />
      <el-table-column prop="leave_count" label="请假" width="70" align="center" />
      <el-table-column prop="cover_count" label="顶班" width="70" align="center" />
      <el-table-column prop="substitute_count" label="代班" width="70" align="center" />
      <el-table-column label="明细" width="80">
        <template #default="{ row }">
          <el-button text type="primary" @click="openDetail(row.person_id, row.name)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer :model-value="!!detail" :title="`${detail?.name} · 考勤明细`" size="480px" @update:model-value="detail = null">
      <el-table :data="detail?.items ?? []" size="small">
        <el-table-column prop="duty_date" label="日期" width="110" />
        <el-table-column prop="shift_name" label="班次" />
        <el-table-column label="类型">
          <template #default="{ row }">{{ kindLabel[row.kind] ?? row.kind }}</template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>
