<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { ShiftOut } from '@/api/types'

const rows = ref<ShiftOut[]>([])
const dialog = ref(false)
const form = ref({ name: '', start_time: '08:00', end_time: '16:00', required_count: 1, color: '#409eff' })

async function load(): Promise<void> {
  rows.value = await api.shifts()
}

async function create(): Promise<void> {
  await api.createShift({ ...form.value, start_time: `${form.value.start_time}:00`, end_time: `${form.value.end_time}:00` })
  ElMessage.success('已新增班次')
  dialog.value = false
  await load()
}

async function disable(row: ShiftOut): Promise<void> {
  await api.disableShift(row.id)
  ElMessage.success('已停用')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>班次配置</h3>
      <el-button type="primary" @click="dialog = true">新增班次</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="name" label="名称" width="110" />
      <el-table-column prop="start_time" label="开始" width="100" />
      <el-table-column label="结束" width="120">
        <template #default="{ row }">
          <span v-if="row.end_time <= row.start_time" style="color: #e6a23c">次日 </span>{{ row.end_time }}
        </template>
      </el-table-column>
      <el-table-column prop="required_count" label="人数" width="80" />
      <el-table-column prop="status" label="状态" width="90" />
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="row.status === 'active'" text type="danger" @click="disable(row)">停用</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" title="新增班次" width="460px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="如：早班" /></el-form-item>
        <el-form-item label="开始">
          <el-time-picker v-model="form.start_time" value-format="HH:mm" format="HH:mm" />
        </el-form-item>
        <el-form-item label="结束">
          <el-time-picker v-model="form.end_time" value-format="HH:mm" format="HH:mm" />
          <div v-if="form.end_time <= form.start_time" style="color: #e6a23c; font-size: 12px; margin-top: 4px">
            结束时间早于开始时间，表示跨天班次（次日 {{ form.end_time }} 结束）
          </div>
        </el-form-item>
        <el-form-item label="人数">
          <el-input-number v-model="form.required_count" :min="1" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
