<script setup lang="ts">
import { onLoad, onShow } from '@dcloudio/uni-app'
import { ref } from 'vue'

import { api } from '@/api/endpoints'

const shiftId = ref<number>(0)
const logs = ref<any[]>([])
const form = ref({
  conclusion: 'normal', equipment_status: '', issues_handling: '',
  handover: '', remark: '', has_broadcast_incident: false,
})
const submitting = ref(false)

async function load(): Promise<void> {
  logs.value = await api.dutyLogs()
}

async function submit(): Promise<void> {
  if (!shiftId.value) {
    uni.showToast({ title: '请从首页选择班次进入', icon: 'none' })
    return
  }
  submitting.value = true
  try {
    await api.createDutyLog({ duty_shift_id: shiftId.value, ...form.value })
    uni.showToast({ title: '已提交' })
    form.value = {
      conclusion: 'normal', equipment_status: '', issues_handling: '',
      handover: '', remark: '', has_broadcast_incident: false,
    }
    await load()
  } finally {
    submitting.value = false
  }
}

function onConclusionChange(e: any): void {
  form.value.conclusion = e.detail.value
}

function onIncidentChange(e: any): void {
  form.value.has_broadcast_incident = e.detail.value
}

onLoad((query) => {
  shiftId.value = Number(query?.shift_id ?? 0)
})
onShow(load)
</script>

<template>
  <view>
    <view class="card">
      <view class="muted" v-if="shiftId">当前班次 #{{ shiftId }}</view>
      <view class="muted" v-else>未指定班次：请从首页「填日志」进入</view>
      <view class="field">
        <text>结论</text>
        <radio-group @change="onConclusionChange">
          <label><radio value="normal" :checked="form.conclusion === 'normal'" />正常</label>
          <label><radio value="abnormal" :checked="form.conclusion === 'abnormal'" />异常</label>
        </radio-group>
      </view>
      <view class="field"><text>设备状况</text><textarea v-model="form.equipment_status" /></view>
      <view class="field"><text>问题处理</text><textarea v-model="form.issues_handling" /></view>
      <view class="field"><text>交接事项</text><textarea v-model="form.handover" /></view>
      <view class="field"><text>安播事故</text>
        <switch :checked="form.has_broadcast_incident" @change="onIncidentChange" />
      </view>
      <button class="primary" :loading="submitting" @click="submit">提交日志</button>
    </view>

    <view class="card">
      <text class="title">最近日志</text>
      <view v-for="l in logs" :key="l.id" class="log-item">
        <view class="row">
          <text>{{ l.duty_date }} {{ l.shift_name }}</text>
          <text :class="l.conclusion === 'normal' ? 'ok' : 'bad'">{{ l.conclusion === 'normal' ? '正常' : '异常' }}</text>
        </view>
        <view class="muted">{{ l.handover || l.remark || '—' }}</view>
      </view>
    </view>
  </view>
</template>

<style>
.field { margin: 12px 0; }
.field text { display: block; margin-bottom: 6px; color: #606266; }
textarea { width: 100%; height: 60px; border: 1px solid #dcdfe6; border-radius: 6px; padding: 8px; box-sizing: border-box; }
.title { font-weight: 600; }
.log-item { border-bottom: 1px solid #f2f3f5; padding: 8px 0; }
.ok { color: #67c23a; }
.bad { color: #f56c6c; }
</style>
