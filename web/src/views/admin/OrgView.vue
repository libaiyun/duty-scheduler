<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'

interface Station { id: number; name: string; status: string }
interface Room { id: number; station_id: number; name: string; status: string }

const stations = ref<Station[]>([])
const rooms = ref<Room[]>([])
const stationDialog = ref(false)
const roomDialog = ref(false)
const stationName = ref('')
const roomForm = ref({ station_id: null as number | null, name: '' })

async function load(): Promise<void> {
  const [s, r] = await Promise.all([api.stations(), api.rooms()])
  stations.value = s
  rooms.value = r
}

async function createStation(): Promise<void> {
  if (!stationName.value.trim()) { ElMessage.warning('请输入台站名称'); return }
  await api.createStation(stationName.value.trim())
  ElMessage.success('台站已创建')
  stationName.value = ''
  stationDialog.value = false
  await load()
}

async function createRoom(): Promise<void> {
  if (!roomForm.value.station_id || !roomForm.value.name.trim()) {
    ElMessage.warning('请选择台站并输入机房名称'); return
  }
  await api.createRoom(roomForm.value.station_id, roomForm.value.name.trim())
  ElMessage.success('机房已创建')
  roomForm.value = { station_id: null, name: '' }
  roomDialog.value = false
  await load()
}

function stationNameOf(id: number): string {
  return stations.value.find((s) => s.id === id)?.name ?? `#${id}`
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title"><h3>台站机房管理</h3></div>

    <el-card style="margin-bottom: 16px">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>台站列表</span>
          <el-button type="primary" size="small" @click="stationDialog = true">新增台站</el-button>
        </div>
      </template>
      <el-table :data="stations" size="small">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="台站名称" />
        <el-table-column label="机房数" width="80">
          <template #default="{ row }">{{ rooms.filter(r => r.station_id === row.id).length }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="80" />
      </el-table>
    </el-card>

    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>机房列表</span>
          <el-button type="primary" size="small" @click="roomDialog = true">新增机房</el-button>
        </div>
      </template>
      <el-table :data="rooms" size="small">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column label="所属台站" width="180">
          <template #default="{ row }">{{ stationNameOf(row.station_id) }}</template>
        </el-table-column>
        <el-table-column prop="name" label="机房名称" />
        <el-table-column prop="status" label="状态" width="80" />
      </el-table>
    </el-card>

    <el-dialog v-model="stationDialog" title="新增台站" width="400px">
      <el-form @submit.prevent="createStation">
        <el-form-item label="台站名称">
          <el-input v-model="stationName" placeholder="如：重庆广播发射台" @keyup.enter="createStation" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="stationDialog = false">取消</el-button>
        <el-button type="primary" @click="createStation">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="roomDialog" title="新增机房" width="400px">
      <el-form @submit.prevent="createRoom">
        <el-form-item label="所属台站">
          <el-select v-model="roomForm.station_id" placeholder="选择台站" style="width: 100%">
            <el-option v-for="s in stations" :key="s.id" :value="s.id" :label="s.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="机房名称">
          <el-input v-model="roomForm.name" placeholder="如：中波机房" @keyup.enter="createRoom" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="roomDialog = false">取消</el-button>
        <el-button type="primary" @click="createRoom">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>
