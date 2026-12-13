<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { DutyLogOut, RosterItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { hm } from '@/utils/time'

const auth = useAuthStore()
const logs = ref<DutyLogOut[]>([])
const todayShifts = ref<RosterItem[]>([])
const safeDays = ref(0)
const dialog = ref(false)
const editingId = ref<number | null>(null)
const form = ref({
  duty_shift_id: 0, conclusion: 'normal' as 'normal' | 'abnormal',
  equipment_status: '', issues_handling: '', handover: '', remark: '', has_broadcast_incident: false,
})

async function load(): Promise<void> {
  logs.value = await api.dutyLogs({ room_id: auth.user?.roomId ?? undefined })
  const today = dayjs().format('YYYY-MM-DD')
  todayShifts.value = (await api.roster(today, today)).filter(
    (r) => r.actual_person_id === auth.user?.id || auth.isDirector,
  )
  const sd = await api.safeDays()
  safeDays.value = sd.safe_days
}

function openCreate(shiftId: number): void {
  editingId.value = null
  form.value = {
    duty_shift_id: shiftId, conclusion: 'normal', equipment_status: '',
    issues_handling: '', handover: '', remark: '', has_broadcast_incident: false,
  }
  dialog.value = true
}

function openEdit(log: DutyLogOut): void {
  editingId.value = log.id
  form.value = {
    duty_shift_id: log.duty_shift_id, conclusion: log.conclusion,
    equipment_status: log.equipment_status ?? '', issues_handling: log.issues_handling ?? '',
    handover: log.handover ?? '', remark: log.remark ?? '', has_broadcast_incident: log.has_broadcast_incident,
  }
  dialog.value = true
}

async function submit(): Promise<void> {
  if (editingId.value) {
    await api.updateDutyLog(editingId.value, {
      conclusion: form.value.conclusion, equipment_status: form.value.equipment_status,
      issues_handling: form.value.issues_handling, handover: form.value.handover,
      remark: form.value.remark, has_broadcast_incident: form.value.has_broadcast_incident,
    })
  } else {
    await api.createDutyLog({ ...form.value })
  }
  ElMessage.success('日志已保存')
  dialog.value = false
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>值班日志</h3>
      <el-tag type="success">安全播出 {{ safeDays }} 天</el-tag>
    </div>

    <el-card v-if="todayShifts.length" style="margin-bottom: 12px">
      <template #header>今日可填写班次</template>
      <div v-for="s in todayShifts" :key="s.id" class="row">
        <span>{{ s.shift_name }} {{ hm(s.start_time) }}-{{ s.end_time <= s.start_time ? '次日' : '' }}{{ hm(s.end_time) }}</span>
        <el-button size="small" type="primary" @click="openCreate(s.id)">填写日志</el-button>
      </div>
    </el-card>

    <el-table :data="logs">
      <el-table-column prop="duty_date" label="日期" width="110" />
      <el-table-column prop="shift_name" label="班次" width="100" />
      <el-table-column prop="author_name" label="填写人" width="100" />
      <el-table-column label="结论" width="90">
        <template #default="{ row }">
          <el-tag :type="row.conclusion === 'normal' ? 'success' : 'danger'">
            {{ row.conclusion === 'normal' ? '正常' : '异常' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="安播事故" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.has_broadcast_incident" type="danger">有</el-tag>
          <span v-else>无</span>
        </template>
      </el-table-column>
      <el-table-column prop="handover" label="交接事项" show-overflow-tooltip />
      <el-table-column label="操作" width="90">
        <template #default="{ row }">
          <el-button v-if="row.editable" text type="primary" @click="openEdit(row)">编辑</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editingId ? '编辑日志' : '填写日志'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="结论">
          <el-radio-group v-model="form.conclusion">
            <el-radio value="normal">正常</el-radio>
            <el-radio value="abnormal">异常</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="设备状况">
          <el-input v-model="form.equipment_status" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="问题处理">
          <el-input v-model="form.issues_handling" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="交接事项">
          <el-input v-model="form.handover" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="安播事故">
          <el-switch v-model="form.has_broadcast_incident" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.row { display: flex; align-items: center; justify-content: space-between; padding: 6px 0; }
</style>
