<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { TemplateOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const step = ref(0)
const form = ref({ station_name: '', room_name: '' })
const counts = ref({ shifts: 0, persons: 0, templates: 0 })
const template = ref<TemplateOut | null>(null)
const hasOrg = ref(false)
const isAdmin = computed(() => auth.isAdmin)
const isDirector = computed(() => auth.isDirector)

async function load(): Promise<void> {
  if (isAdmin.value) {
    try {
      const stations = await api.stations()
      hasOrg.value = stations.length > 0
    } catch {
      hasOrg.value = false
    }
    step.value = hasOrg.value ? 1 : 0
    counts.value = { shifts: 0, persons: 0, templates: 0 }
    return
  }

  if (isDirector.value) {
    // director 不调 stations（admin only），直接加载本机房班次/人员/模板
    const [shifts, persons] = await Promise.all([api.shifts(), api.persons()])
    const tpl = await api.template().catch(() => null)
    counts.value = { shifts: shifts.length, persons: persons.length, templates: tpl ? 1 : 0 }
    template.value = tpl
    step.value = 1
  }
}

async function createOrg(): Promise<void> {
  if (!isAdmin.value) {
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
    return
  }
  const station = await api.createStation(form.value.station_name)
  await api.createRoom(station.id, form.value.room_name)
  ElMessage.success('台站与机房已创建')
  hasOrg.value = true
  step.value = 1
}

async function generateRoster(): Promise<void> {
  if (!template.value) {
    ElMessage.warning('请先创建排班模板')
    return
  }
  await api.extendRoster()
  ElMessage.success('已生成排班，可到排班日历查看')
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
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="step === 1 && isAdmin">
      <el-alert type="success" :closable="false" show-icon title="台站与机房已就绪" />
      <p style="margin: 16px 0">
        班次、排班模板与人员配置由<b>机房主任</b>完成。请先在「人员管理」中创建主任账号，
        由主任登录后继续第 2–4 步；或直接使用现有主任账号登录完成配置。
      </p>
      <el-button type="primary" @click="router.push('/admin/persons')">去创建主任账号</el-button>
      <el-button @click="router.push('/roster')">查看排班日历</el-button>
    </el-card>

    <el-card v-if="step === 1 && isDirector">
      <p>当前班次定义：<b>{{ counts.shifts }}</b> 个。请先配置班次（名称、起止时间、每班人数）。</p>
      <el-button type="primary" @click="router.push('/admin/shifts')">去配置班次</el-button>
      <el-button @click="step = 2">已完成，下一步</el-button>
    </el-card>

    <el-card v-if="step === 2 && isDirector">
      <p>
        人员：<b>{{ counts.persons }}</b> 人；模板：<b>{{ counts.templates }}</b> 个。
      </p>
      <el-button @click="router.push('/admin/persons')">去添加人员</el-button>
      <el-button @click="router.push('/admin/templates')">去创建/编辑模板</el-button>
      <div style="margin-top: 16px">
        <template v-if="template && template.current_version">
          <el-tag type="success">当前 v{{ template.current_version.version_number }}</el-tag>
          <span style="margin-left:8px;color:#606266">
            {{ template.name }} · 循环 {{ template.current_version.cycle_days }} 天 · 生效 {{ template.current_version.effective_from }}
          </span>
          <el-button type="primary" style="margin-left: 12px" @click="generateRoster">生成排班</el-button>
        </template>
        <el-alert v-else type="warning" :closable="false" show-icon title="请先创建排班模板" />
      </div>
    </el-card>

    <el-card v-if="step === 3">
      <el-result icon="success" title="初始化完成" sub-title="排班已生成，可到排班日历查看或微调模板后重排。" />
      <el-button type="primary" @click="router.push('/roster')">查看排班日历</el-button>
    </el-card>
  </div>
</template>
