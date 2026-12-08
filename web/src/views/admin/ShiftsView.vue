<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { ShiftOut } from '@/api/types'

const rows = ref<ShiftOut[]>([])
const dialog = ref(false)
const editingId = ref<number | null>(null)
const emptyForm = () => ({
  name: '',
  start_time: '08:00',
  end_time: '16:00',
  required_count: 1,
  color: '#409eff',
})
const form = ref(emptyForm())

async function load(): Promise<void> {
  rows.value = await api.shifts()
}

/** 时间显示统一为 HH:mm，与模板页一致 */
function hm(t: string): string {
  return t.slice(0, 5)
}

function openCreate(): void {
  editingId.value = null
  form.value = emptyForm()
  dialog.value = true
}

function openEdit(row: ShiftOut): void {
  editingId.value = row.id
  form.value = {
    name: row.name,
    start_time: row.start_time.slice(0, 5),
    end_time: row.end_time.slice(0, 5),
    required_count: row.required_count,
    color: row.color,
  }
  dialog.value = true
}

async function save(): Promise<void> {
  if (!form.value.name.trim()) {
    ElMessage.warning('请填写班次名称')
    return
  }
  const payload = {
    ...form.value,
    start_time: `${form.value.start_time}:00`,
    end_time: `${form.value.end_time}:00`,
  }
  if (editingId.value === null) {
    await api.createShift(payload)
    ElMessage.success('已新增班次')
  } else {
    await api.updateShift(editingId.value, payload)
    ElMessage.success('已保存修改')
  }
  dialog.value = false
  await load()
}

/** 班次是否被当前模板或草稿引用 */
async function usedByTemplate(id: number): Promise<boolean> {
  const tpl = await api.template()
  if (!tpl) return false
  const ids = [tpl.current_version_id, tpl.draft_version?.id].filter((v): v is number => v != null)
  for (const vid of ids) {
    const detail = await api.getVersion(tpl.id, vid)
    if (detail.shifts.some((s) => s.shift_def_id === id)) return true
  }
  return false
}

async function disable(row: ShiftOut): Promise<void> {
  let used = false
  try {
    used = await usedByTemplate(row.id)
  } catch {
    used = false
  }
  const message = used
    ? `班次「${row.name}」正在当前排班模板中使用，停用后模板将无法保存，需重新启用。确认停用？`
    : `停用后，后续排班与新建模板不再使用班次「${row.name}」。确认停用？`
  try {
    await ElMessageBox.confirm(message, '停用班次', {
      type: 'warning', confirmButtonText: '停用', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  await api.disableShift(row.id)
  ElMessage.success(`已停用「${row.name}」，后续排班模板不再生成该班次`)
  await load()
}

async function enable(row: ShiftOut): Promise<void> {
  await api.enableShift(row.id)
  ElMessage.success(`已启用「${row.name}」`)
  await load()
}

async function remove(row: ShiftOut): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除班次「${row.name}」吗？删除后不可恢复。已被模板或排班引用的班次不能删除。`,
      '删除班次',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await api.deleteShift(row.id)
    ElMessage.success('已删除')
    await load()
  } catch {
    // 错误提示由 axios 拦截器统一弹出（如存在引用返回 409）
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>班次配置</h3>
      <el-button type="primary" @click="openCreate">新增班次</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="name" label="名称" width="110" />
      <el-table-column label="开始" width="100">
        <template #default="{ row }">{{ hm(row.start_time) }}</template>
      </el-table-column>
      <el-table-column label="结束" width="120">
        <template #default="{ row }">
          <span v-if="row.end_time <= row.start_time" style="color: #e6a23c">次日 </span>{{ hm(row.end_time) }}
        </template>
      </el-table-column>
      <el-table-column prop="required_count" label="人数" width="80" />
      <el-table-column label="颜色" width="80">
        <template #default="{ row }">
          <span :style="{ display: 'inline-block', width: '16px', height: '16px', borderRadius: '4px', background: row.color }" />
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200">
        <template #default="{ row }">
          <el-button text type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="row.status === 'active'" text type="warning" @click="disable(row)">停用</el-button>
          <el-button v-else text type="success" @click="enable(row)">启用</el-button>
          <el-button text type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editingId === null ? '新增班次' : '编辑班次'" width="460px">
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
        <el-form-item label="颜色">
          <el-color-picker v-model="form.color" />
        </el-form-item>
      </el-form>
      <div v-if="editingId !== null" style="color: #909399; font-size: 12px">
        修改不会影响已生成的历史排班记录，仅对后续模板生成生效。
      </div>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
