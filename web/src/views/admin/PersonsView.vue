<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

interface Room { id: number; station_id: number; name: string; status: string }

const auth = useAuthStore()
const persons = ref<PersonOut[]>([])
const rooms = ref<Room[]>([])
const currentRoomId = ref<number | null>(null)
const dialog = ref(false)
const editing = ref<PersonOut | null>(null)
const saving = ref(false)

const form = ref({
  name: '', phone: '', role: 'operator', username: '', password: '',
})

const isAdmin = computed(() => auth.isAdmin)
const roleLabels: Record<string, string> = {
  admin: '系统管理员',
  director: '机房主任',
  operator: '值机员',
  maintenance: '检修班',
}
const roleOptions = computed(() => {
  const opts = [
    { value: 'operator', label: '值机员' },
    { value: 'maintenance', label: '检修班' },
    { value: 'director', label: '机房主任' },
  ]
  if (editing.value?.role === 'admin') {
    opts.push({ value: 'admin', label: '系统管理员' })
  }
  return opts
})
const isEditingAdmin = computed(() => editing.value?.role === 'admin')

async function loadRooms(): Promise<void> {
  rooms.value = (await api.rooms()).filter((r) => r.status === 'active')
  if (isAdmin.value) {
    if (currentRoomId.value === null || !rooms.value.some((r) => r.id === currentRoomId.value)) {
      currentRoomId.value = rooms.value[0]?.id ?? null
    }
  } else {
    // 主任：接口仅返回本机房
    currentRoomId.value = rooms.value[0]?.id ?? auth.user?.roomId ?? null
  }
}

async function load(): Promise<void> {
  if (isAdmin.value) {
    await loadRooms()
    persons.value = await api.persons(currentRoomId.value ?? undefined)
  } else {
    // 非管理员只管理本机房，不需要机房选择
    persons.value = await api.persons()
  }
}

function openCreate(): void {
  editing.value = null
  form.value = { name: '', phone: '', role: 'operator', username: '', password: '123456' }
  dialog.value = true
}

function openEdit(p: PersonOut): void {
  editing.value = p
  form.value = { name: p.name, phone: p.phone ?? '', role: p.role, username: p.username ?? '', password: '' }
  dialog.value = true
}

async function submit(): Promise<void> {
  if (saving.value) return
  if (!form.value.name.trim()) { ElMessage.warning('请输入姓名'); return }
  if (form.value.password && form.value.password.length < 6) {
    ElMessage.warning('密码至少 6 位'); return
  }
  saving.value = true
  try {
    if (editing.value) {
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(), phone: form.value.phone || null, role: form.value.role,
      }
      if (form.value.password) payload.password = form.value.password
      await api.updatePerson(editing.value.id, payload)
      ElMessage.success('已保存')
    } else {
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(), phone: form.value.phone || null, role: form.value.role,
        username: form.value.username.trim() || null,
        password: form.value.password || null,
      }
      if (isAdmin.value && currentRoomId.value) payload.room_id = currentRoomId.value
      const created = await api.createPerson(payload)
      ElMessage.success(`已创建，登录名 ${created.username}，初始密码 ${form.value.password || '123456'}`)
    }
    dialog.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function toggle(p: PersonOut): Promise<void> {
  if (p.status === 'active') {
    await api.disablePerson(p.id)
    ElMessage.success('已停用')
  } else {
    await api.enablePerson(p.id)
    ElMessage.success('已启用')
  }
  await load()
}

async function remove(p: PersonOut): Promise<void> {
  try {
    await ElMessageBox.confirm(`确定删除人员「${p.name}」？删除后不可恢复。`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await api.deletePerson(p.id)
    ElMessage.success('已删除')
    await load()
  } catch {
    // 全局拦截器已提示（如存在业务记录不可删除）
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>人员管理</h3>
      <div class="room-picker">
        <template v-if="isAdmin">
          <span class="dim">当前机房：</span>
          <el-select v-model="currentRoomId" size="small" style="width: 160px" @change="load">
            <el-option v-for="r in rooms" :key="r.id" :value="r.id" :label="r.name" />
          </el-select>
        </template>
        <el-button type="primary" :disabled="isAdmin && !currentRoomId" @click="openCreate">新增人员</el-button>
      </div>
    </div>

    <el-table :data="persons" size="small">
      <el-table-column prop="name" label="姓名" width="100" />
      <el-table-column prop="username" label="登录名" width="130" />
      <el-table-column label="角色" width="110">
        <template #default="{ row }">{{ roleLabels[row.role] ?? row.role }}</template>
      </el-table-column>
      <el-table-column prop="phone" label="电话" width="130" />
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <template v-if="row.role !== 'admin' && row.id !== auth.user?.id">
            <el-button link :type="row.status === 'active' ? 'danger' : 'success'" size="small" @click="toggle(row)">
              {{ row.status === 'active' ? '停用' : '启用' }}
            </el-button>
            <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
          <span v-else-if="row.role === 'admin'" class="dim">不可停用</span>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editing ? '编辑人员' : '新增人员'" width="520px">
      <el-form label-width="96px">
        <el-form-item label="姓名">
          <el-input v-model="form.name" placeholder="请输入姓名" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role" style="width: 100%" :disabled="isEditingAdmin">
            <el-option v-for="o in roleOptions" :key="o.value" :value="o.value" :label="o.label" />
          </el-select>
        </el-form-item>
        <el-form-item label="电话">
          <el-input v-model="form.phone" placeholder="选填" />
        </el-form-item>
        <el-form-item v-if="!editing" label="登录名">
          <el-input v-model="form.username" placeholder="留空将自动用姓名拼音" />
        </el-form-item>
        <el-form-item :label="editing ? '重置密码' : '初始密码'">
          <el-input v-model="form.password" type="password" show-password
                    :placeholder="editing ? '留空则不修改' : '默认 123456'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">
          {{ editing ? '保存' : '创建' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-title { display: flex; align-items: center; justify-content: space-between; }
.room-picker { display: flex; align-items: center; gap: 8px; }
.dim { color: #909399; font-size: 13px; }
</style>
