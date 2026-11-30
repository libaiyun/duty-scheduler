<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut, ShiftOut, TemplateOut } from '@/api/types'

const templates = ref<TemplateOut[]>([])
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])
const dialog = ref(false)
const cycleDays = ref(3)
const effectiveFrom = ref(new Date().toISOString().slice(0, 10))
const slots = ref<{ day_index: number; shift_def_id: number; person_id: number; slot_index: number }[]>([])

async function load(): Promise<void> {
  templates.value = await api.templates()
  shifts.value = await api.shifts()
  persons.value = (await api.persons()).filter((p) => p.status === 'active')
}

function addSlot(): void {
  slots.value.push({ day_index: 1, shift_def_id: shifts.value[0]?.id ?? 0, person_id: persons.value[0]?.id ?? 0, slot_index: 0 })
}

async function create(): Promise<void> {
  if (!slots.value.length) {
    ElMessage.warning('请至少添加一格')
    return
  }
  await api.createTemplate({
    cycle_days: cycleDays.value, effective_from: effectiveFrom.value, slots: slots.value,
  })
  ElMessage.success('新版本模板已创建，可到排班日历点击「续展/应用」生效')
  dialog.value = false
  slots.value = []
  await load()
}

async function apply(t: TemplateOut): Promise<void> {
  await api.applyTemplate(t.id)
  ElMessage.success('已按该模板重排未来排班')
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>排班模板</h3>
      <el-button type="primary" @click="dialog = true">新建版本</el-button>
    </div>

    <el-card v-for="t in templates" :key="t.id" class="tpl">
      <div class="head">
        <span>v{{ t.version }} · {{ t.cycle_days }} 天循环 · 生效 {{ t.effective_from }} · {{ t.status }}</span>
        <el-button v-if="t.status === 'active'" size="small" @click="apply(t)">按此模板重排</el-button>
      </div>
      <div class="slots">
        <el-tag v-for="(s, i) in t.slots" :key="i" size="small" style="margin: 2px">
          第{{ s.day_index }}天 / 班次{{ s.shift_def_id }} / 人员{{ s.person_id }}
        </el-tag>
      </div>
    </el-card>
    <el-empty v-if="!templates.length" description="暂无模板" />

    <el-dialog v-model="dialog" title="新建模板版本" width="640px">
      <el-form label-width="90px">
        <el-form-item label="循环天数"><el-input-number v-model="cycleDays" :min="1" :max="31" /></el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
      </el-form>
      <el-table :data="slots" size="small">
        <el-table-column label="第几天" width="100">
          <template #default="{ row }"><el-input-number v-model="row.day_index" :min="1" size="small" /></template>
        </el-table-column>
        <el-table-column label="班次">
          <template #default="{ row }">
            <el-select v-model="row.shift_def_id" size="small">
              <el-option v-for="s in shifts" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="人员">
          <template #default="{ row }">
            <el-select v-model="row.person_id" size="small">
              <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="岗位序号" width="110">
          <template #default="{ row }"><el-input-number v-model="row.slot_index" :min="0" size="small" /></template>
        </el-table-column>
      </el-table>
      <el-button style="margin-top: 8px" @click="addSlot">添加一格</el-button>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.tpl { margin-bottom: 10px; }
.head { display: flex; justify-content: space-between; align-items: center; }
.slots { margin-top: 8px; }
</style>
