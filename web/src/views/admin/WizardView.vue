<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { TemplateOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const step = ref(0)
const form = ref({ station_name: '', room_name: '' })
const counts = ref({ shifts: 0, persons: 0, templates: 0 })
const templates = ref<TemplateOut[]>([])
const chosen = ref<number | null>(null)
const hasOrg = ref(false)

async function load(): Promise<void> {
  try {
    const stations = await api.stations()
    hasOrg.value = stations.length > 0
  } catch {
    hasOrg.value = false
  }
  if (hasOrg.value) {
    ElMessage.info('已检测到现有台站机房，跳至下一步')
    step.value = 1
  }
  const [shifts, persons, tpls] = await Promise.all([api.shifts(), api.persons(), api.templates()])
  counts.value = { shifts: shifts.length, persons: persons.length, templates: tpls.length }
  templates.value = tpls
  chosen.value = tpls.find((t) => t.status === 'active')?.id ?? null
}

async function createOrg(): Promise<void> {
  if (!auth.isAdmin) {
    ElMessage.warning('仅管理员可创建台站与机房')
    return
  }
  if (!form.value.station_name || !form.value.room_name) {
    ElMessage.warning('请填写台站与机房名称')
    return
  }
  if (hasOrg.value) {
    ElMessage.info('已有台站机房，跳过创建')
    step.value = 1
    await load()
    return
  }
  const station = await api.createStation(form.value.station_name)
  await api.createRoom(station.id, form.value.room_name)
  ElMessage.success('台站与机房已创建')
  step.value = 1
  await load()
}

async function applyTemplate(): Promise<void> {
  if (!chosen.value) {
    ElMessage.warning('请先创建排班模板')
    return
  }
  await api.applyTemplate(chosen.value)
  ElMessage.success('已按模板生成排班，可到排班日历查看')
  step.value = 3
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title"><h3>机房初始化向导</h3></div>
    <el-steps :active="step" finish-status="success" style="margin-bottom: 20px">
      <el-step title="建台站机房" />
      <el-step title="配班次" />
      <el-step title="配模板与人员" />
      <el-step title="生成排班" />
    </el-steps>

    <el-card v-if="step === 0">
      <el-form label-width="100px" style="max-width: 460px">
        <el-form-item label="台站名称">
          <el-input v-model="form.station_name" placeholder="如：重庆广播发射台" />
        </el-form-item>
        <el-form-item label="机房名称">
          <el-input v-model="form.room_name" placeholder="如：中波机房" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="createOrg">创建并继续</el-button>
          <el-button v-if="!auth.isAdmin" @click="step = 1">跳过（机房已存在）</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="step === 1">
      <p>当前班次定义：<b>{{ counts.shifts }}</b> 个。请先配置班次（名称、起止时间、每班人数）。</p>
      <el-button type="primary" @click="router.push('/admin/shifts')">去配置班次</el-button>
      <el-button @click="step = 2">已完成，下一步</el-button>
    </el-card>

    <el-card v-if="step === 2">
      <p>
        人员：<b>{{ counts.persons }}</b> 人；模板：<b>{{ counts.templates }}</b> 个。
      </p>
      <el-button @click="router.push('/admin/persons')">去添加人员</el-button>
      <el-button @click="router.push('/admin/templates')">去创建模板</el-button>
      <div style="margin-top: 16px">
        <el-select v-model="chosen" placeholder="选择要应用的模板" style="width: 240px">
          <el-option v-for="t in templates" :key="t.id" :value="t.id"
                     :label="`v${t.version} · ${t.cycle_days} 天循环 · ${t.effective_from}`" />
        </el-select>
        <el-button type="primary" style="margin-left: 8px" @click="applyTemplate">生成排班</el-button>
      </div>
    </el-card>

    <el-card v-if="step === 3">
      <el-result icon="success" title="初始化完成" sub-title="排班已生成，可到排班日历查看或微调模板后重排。" />
      <el-button type="primary" @click="router.push('/roster')">查看排班日历</el-button>
    </el-card>
  </div>
</template>
