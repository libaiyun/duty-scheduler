<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref<PersonOut[]>([])
const rooms = ref<{ id: number; name: string }[]>([])
const dialog = ref(false)

function emptyForm(): { room_id: number | null; name: string; role: string; username: string; password: string; phone: string; employee_no: string } {
  return { room_id: rooms.value[0]?.id ?? null, name: '', role: 'operator', username: '', password: '', phone: '', employee_no: '' }
}

const form = ref(emptyForm())

async function load(): Promise<void> {
  rows.value = await api.persons()
}

async function create(): Promise<void> {
  await api.createPerson({ ...form.value })
  ElMessage.success('已新增')
  dialog.value = false
  form.value = emptyForm()
  await load()
}

function openDialog(): void {
  form.value = emptyForm()
  dialog.value = true
}

async function toggle(row: PersonOut): Promise<void> {
  if (row.status === 'active') await api.disablePerson(row.id)
  else await api.enablePerson(row.id)
  await load()
}

onMounted(async () => {
  if (auth.isAdmin) rooms.value = await api.rooms()
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>人员管理</h3>
      <el-button type="primary" @click="openDialog">新增人员</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="name" label="姓名" width="100" />
      <el-table-column prop="role" label="角色" width="110" />
      <el-table-column prop="username" label="账号" width="120" />
      <el-table-column prop="employee_no" label="工号" width="100" />
      <el-table-column prop="phone" label="电话" />
      <el-table-column prop="status" label="状态" width="90" />
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="row.id !== auth.user?.id" text type="primary" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" title="新增人员" width="480px">
      <el-form label-width="80px">
        <el-form-item v-if="auth.isAdmin" label="机房">
          <el-select v-model="form.room_id" placeholder="选择机房">
            <el-option v-for="r in rooms" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="姓名"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role">
            <el-option label="值机员" value="operator" />
            <el-option label="检修班" value="maintenance" />
            <el-option v-if="auth.isDirector" label="机房主任" value="director" />
            <el-option v-if="auth.isAdmin" label="管理员" value="admin" />
          </el-select>
        </el-form-item>
        <el-form-item label="账号"><el-input v-model="form.username" /></el-form-item>
        <el-form-item label="初始密码"><el-input v-model="form.password" show-password /></el-form-item>
        <el-form-item label="工号"><el-input v-model="form.employee_no" /></el-form-item>
        <el-form-item label="电话"><el-input v-model="form.phone" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
