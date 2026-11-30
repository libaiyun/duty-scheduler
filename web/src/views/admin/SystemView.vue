<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const holidays = ref<{ id: number; holiday_date: string; name: string }[]>([])
const form = ref({ holiday_date: '', name: '', type: 'holiday' })

async function load(): Promise<void> {
  holidays.value = await api.holidays()
}

async function addHoliday(): Promise<void> {
  if (!form.value.holiday_date || !form.value.name) return
  await api.createHoliday({ ...form.value })
  ElMessage.success('已添加节假日')
  form.value = { holiday_date: '', name: '', type: 'holiday' }
  await load()
}

async function resetDemo(): Promise<void> {
  await ElMessageBox.confirm('将清空全部数据并重建演示数据，确认继续？', '重置演示数据', { type: 'warning' })
  await api.resetDemo()
  ElMessage.success('演示数据已重建，请用 admin / admin123 重新登录')
  auth.logout()
  location.href = '/login'
}

onMounted(load)
</script>

<template>
  <div class="page">
    <el-card>
      <template #header>节假日</template>
      <el-form inline>
        <el-form-item label="日期">
          <el-date-picker v-model="form.holiday_date" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="如：元旦" /></el-form-item>
        <el-form-item><el-button type="primary" @click="addHoliday">添加</el-button></el-form-item>
      </el-form>
      <el-table :data="holidays" size="small">
        <el-table-column prop="holiday_date" label="日期" width="120" />
        <el-table-column prop="name" label="名称" />
      </el-table>
    </el-card>

    <el-card style="margin-top: 12px">
      <template #header>演示数据</template>
      <p class="hint">重置后管理员账号为 admin / admin123，其余演示账号密码 123456。</p>
      <el-button type="danger" @click="resetDemo">重置演示数据</el-button>
    </el-card>
  </div>
</template>

<style scoped>
.hint { color: #909399; font-size: 13px; }
</style>
