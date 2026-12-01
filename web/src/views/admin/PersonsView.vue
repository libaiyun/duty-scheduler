<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

interface Station { id: number; name: string; status: string }
interface Room { id: number; station_id: number; name: string; status: string }

const auth = useAuthStore()
const persons = ref<PersonOut[]>([])
const stations = ref<Station[]>([])
const rooms = ref<Room[]>([])
const dialog = ref(false)
const editing = ref<PersonOut | null>(null)
const saving = ref(false)

const form = ref({
  name: '',
  employee_no: '',
  phone: '',
  role: 'operator',
  station_id: null as number | null,
  room_id: null as number | null,
  username: '',
  password: '',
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
  // 仅当编辑的目标本身就是系统管理员时，才显示该选项（且禁用）
  if (editing.value?.role === 'admin') {
    opts.push({ value: 'admin', label: '系统管理员' })
  }
  return opts
})

const isEditingAdmin = computed(() => editing.value?.role === 'admin')

const formRooms = computed(() =>
  form.value.station_id === null ? rooms.value : rooms.value.filter((r) => r.station_id === form.value.station_id),
)
const needRoom = computed(() => form.value.role !== 'admin')

function stationName(roomId: number | null): string {
  if (roomId === null) return '—'
  const room = rooms.value.find((r) => r.id === roomId)
  if (!room) return '—'
  return stations.value.find((s) => s.id === room.station_id)?.name ?? '—'
}

function roomName(roomId: number | null): string {
  if (roomId === null) return '全站'
  const room = rooms.value.find((r) => r.id === roomId)
  if (room) return room.name
  return isAdmin.value ? '—' : '本机房'
}

async function load(): Promise<void> {
  persons.value = await api.persons()
  if (isAdmin.value) {
    const [s, r] = await Promise.all([api.stations(), api.rooms()])
    stations.value = s
    rooms.value = r
  }
}

function openCreate(): void {
  editing.value = null
  form.value = {
    name: '', employee_no: '', phone: '', role: 'operator',
    station_id: isAdmin.value ? (stations.value[0]?.id ?? null) : null,
    room_id: null,
    username: '', password: '',
  }
  if (isAdmin.value) {
    form.value.room_id = formRooms.value[0]?.id ?? null
  }
  dialog.value = true
}

function openEdit(p: PersonOut): void {
  editing.value = p
  const room = rooms.value.find((r) => r.id === p.room_id)
  form.value = {
    name: p.name,
    employee_no: p.employee_no ?? '',
    phone: p.phone ?? '',
    role: p.role,
    station_id: room?.station_id ?? null,
    room_id: p.room_id,
    username: p.username ?? '',
    password: '',
  }
  dialog.value = true
}

function onStationChange(): void {
  form.value.room_id = formRooms.value[0]?.id ?? null
}

async function submit(): Promise<void> {
  if (saving.value) return
  if (!form.value.name.trim()) { ElMessage.warning('请输入姓名'); return }
  if (needRoom.value && !form.value.room_id) { ElMessage.warning('请选择机房'); return }

  saving.value = true
  try {
    if (editing.value) {
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(),
        phone: form.value.phone || null,
        role: form.value.role,
      }
      if (isAdmin.value && needRoom.value) payload.room_id = form.value.room_id
      if (form.value.password) payload.password = form.value.password
      await api.updatePerson(editing.value.id, payload)
      ElMessage.success('已保存')
    } else {
      if (!form.value.username.trim()) { ElMessage.warning('请输入登录名'); return }
      if (!form.value.password || form.value.password.length < 6) {
        ElMessage.warning('初始密码至少 6 位'); return
      }
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(),
        employee_no: form.value.employee_no || null,
        phone: form.value.phone || null,
        role: form.value.role,
        username: form.value.username.trim(),
        password: form.value.password,
      }
      if (isAdmin.value && needRoom.value) payload.room_id = form.value.room_id
      await api.createPerson(payload)
      ElMessage.success('人员已创建')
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

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>人员管理</h3>
      <el-button type="primary" @click="openCreate">新增人员</el-button>
    </div>

    <el-table :data="persons" size="small">
      <el-table-column prop="name" label="姓名" width="100" />
      <el-table-column prop="username" label="登录名" width="110" />
      <el-table-column label="角色" width="110">
        <template #default="{ row }">{{ roleLabels[row.role] ?? row.role }}</template>
      </el-table-column>
      <el-table-column prop="employee_no" label="工号" width="90" />
      <el-table-column prop="phone" label="电话" width="120" />
      <el-table-column v-if="isAdmin" label="台站" width="150">
        <template #default="{ row }">{{ stationName(row.room_id) }}</template>
      </el-table-column>
      <el-table-column label="机房" width="120">
        <template #default="{ row }">{{ roomName(row.room_id) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="row.role !== 'admin'" link :type="row.status === 'active' ? 'danger' : 'success'" size="small" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
          <el-tooltip v-else content="系统管理员账号不可停用">
            <span style="color: #909399; font-size: 12px">不可停用</span>
          </el-tooltip>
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
        <template v-if="isAdmin && needRoom">
          <el-form-item label="台站">
            <el-select v-model="form.station_id" style="width: 100%" @change="onStationChange">
              <el-option v-for="s in stations" :key="s.id" :value="s.id" :label="s.name" />
            </el-select>
          </el-form-item>
          <el-form-item label="机房">
            <el-select v-model="form.room_id" style="width: 100%">
              <el-option v-for="r in formRooms" :key="r.id" :value="r.id" :label="r.name" />
            </el-select>
          </el-form-item>
        </template>
        <el-form-item v-else-if="isAdmin" label="所属">
          <span style="color: #909399">系统管理员不绑定台站机房</span>
        </el-form-item>
        <el-form-item label="工号">
          <el-input v-model="form.employee_no" placeholder="选填" :disabled="!!editing" />
        </el-form-item>
        <el-form-item label="电话">
          <el-input v-model="form.phone" placeholder="选填" />
        </el-form-item>
        <el-form-item v-if="!editing" label="登录名">
          <el-input v-model="form.username" placeholder="用于登录" />
        </el-form-item>
        <el-form-item :label="editing ? '重置密码' : '初始密码'">
          <el-input v-model="form.password" type="password" show-password
                    :placeholder="editing ? '留空则不修改' : '至少 6 位'" />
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
