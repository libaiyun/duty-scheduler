<script setup lang="ts">
import dayjs from 'dayjs'
import { onShow } from '@dcloudio/uni-app'
import { computed, ref } from 'vue'

import { api } from '@/api/endpoints'

const leaveTypes = ['事假', '病假', '年假', '调休', '其他']

const leaves = ref<any[]>([])
const mode = ref<'week' | 'range'>('week')
const weekStart = ref(dayjs().startOf('week'))
const available = ref<any[]>([])
const skipped = ref<any[]>([])
const checked = ref<number[]>([])
const range = ref<[string, string]>([dayjs().format('YYYY-MM-DD'), dayjs().add(3, 'day').format('YYYY-MM-DD')])
const form = ref({ leave_type: '事假', reason: '' })
const showForm = ref(false)
const submitting = ref(false)

const statusLabel: Record<string, string> = {
  pending: '待审批', awaiting_coverage: '待顶班', approved: '已生效',
  rejected: '已驳回', withdrawn: '已撤回', voided: '已作废',
}

const weekLabel = computed(() => `${weekStart.value.format('MM-DD')} ~ ${weekStart.value.add(6, 'day').format('MM-DD')}`)

async function loadLeaves(): Promise<void> {
  leaves.value = await api.myLeaves()
}

async function loadOptions(): Promise<void> {
  const from = mode.value === 'week' ? weekStart.value.format('YYYY-MM-DD') : range.value[0]
  const to = mode.value === 'week' ? weekStart.value.add(6, 'day').format('YYYY-MM-DD') : range.value[1]
  const data = await api.leaveOptions(from, to)
  available.value = data.available
  skipped.value = data.skipped
  checked.value = data.available.map((o: any) => o.duty_shift_id)
}

function toggleForm(): void {
  showForm.value = !showForm.value
  if (showForm.value) loadOptions()
}

function prevWeek(): void {
  weekStart.value = weekStart.value.subtract(7, 'day')
  loadOptions()
}

function nextWeek(): void {
  weekStart.value = weekStart.value.add(7, 'day')
  loadOptions()
}

function onTypeChange(e: any): void {
  form.value.leave_type = leaveTypes[e.detail.value]
}

function onModeChange(e: any): void {
  mode.value = e.detail.value
  loadOptions()
}

function onRangeStart(e: any): void {
  range.value = [e.detail.value, range.value[1]]
  loadOptions()
}

function onRangeEnd(e: any): void {
  range.value = [range.value[0], e.detail.value]
  loadOptions()
}

function toggle(id: number): void {
  checked.value = checked.value.includes(id)
    ? checked.value.filter((x) => x !== id)
    : [...checked.value, id]
}

async function submit(): Promise<void> {
  if (!form.value.reason.trim()) {
    uni.showToast({ title: '请填写原因', icon: 'none' })
    return
  }
  submitting.value = true
  try {
    if (mode.value === 'week') {
      if (!checked.value.length) {
        uni.showToast({ title: '请选择班次', icon: 'none' })
        return
      }
      await api.createLeave({ leave_type: form.value.leave_type, reason: form.value.reason, shift_ids: checked.value })
    } else {
      await api.createLeave({
        leave_type: form.value.leave_type, reason: form.value.reason,
        date_from: range.value[0], date_to: range.value[1],
      })
    }
    uni.showToast({ title: '已提交' })
    showForm.value = false
    await loadLeaves()
  } finally {
    submitting.value = false
  }
}

async function withdraw(id: number): Promise<void> {
  await api.withdrawLeave(id)
  uni.showToast({ title: '已撤回' })
  await loadLeaves()
}

onShow(loadLeaves)
</script>

<template>
  <view>
    <view class="card">
      <button class="primary" @click="toggleForm">发起请假</button>
    </view>

    <view v-if="showForm" class="card">
      <view class="field">
        <text>请假类型</text>
        <picker :range="leaveTypes" @change="onTypeChange">
          <view class="picker">{{ form.leave_type }}</view>
        </picker>
      </view>
      <view class="field">
        <text>选择方式</text>
        <radio-group @change="onModeChange">
          <label><radio value="week" :checked="mode === 'week'" />按周</label>
          <label><radio value="range" :checked="mode === 'range'" />日期范围</label>
        </radio-group>
      </view>

      <view v-if="mode === 'week'" class="field">
        <view class="row">
          <button size="mini" @click="prevWeek">上一周</button>
          <text>{{ weekLabel }}</text>
          <button size="mini" @click="nextWeek">下一周</button>
        </view>
        <view v-for="o in available" :key="o.duty_shift_id" class="row option" @click="toggle(o.duty_shift_id)">
          <text>{{ o.duty_date }} {{ o.shift_name }} {{ o.start_time }}-{{ o.end_time }}</text>
          <text :class="checked.includes(o.duty_shift_id) ? 'ok' : 'muted'">{{ checked.includes(o.duty_shift_id) ? '已选' : '选择' }}</text>
        </view>
      </view>

      <view v-else class="field">
        <picker mode="date" :value="range[0]" @change="onRangeStart">
          <view class="picker">开始 {{ range[0] }}</view>
        </picker>
        <picker mode="date" :value="range[1]" @change="onRangeEnd">
          <view class="picker">结束 {{ range[1] }}</view>
        </picker>
        <view v-for="o in available" :key="o.duty_shift_id" class="option">
          {{ o.duty_date }} {{ o.shift_name }}
        </view>
      </view>

      <view v-if="skipped.length" class="field">
        <text class="muted">已跳过</text>
        <view v-for="s in skipped" :key="s.duty_shift_id" class="skip">{{ s.duty_date }} {{ s.shift_name }}：{{ s.reason }}</view>
      </view>

      <view class="field"><text>请假原因</text><textarea v-model="form.reason" /></view>
      <button class="primary" :loading="submitting" @click="submit">提交</button>
    </view>

    <view class="card">
      <text class="title">我的请假单</text>
      <view v-for="l in leaves" :key="l.id" class="leave-item">
        <view class="row">
          <text>{{ l.date_from }} ~ {{ l.date_to }} · {{ l.leave_type }}</text>
          <text class="muted">{{ statusLabel[l.status] ?? l.status }}</text>
        </view>
        <view class="muted">{{ l.reason }}</view>
        <button v-if="['pending', 'awaiting_coverage', 'approved'].includes(l.status)"
                size="mini" @click="withdraw(l.id)">撤回</button>
      </view>
      <view v-if="!leaves.length" class="muted">暂无请假记录</view>
    </view>
  </view>
</template>

<style>
.field { margin: 12px 0; }
.field text { display: block; margin-bottom: 6px; color: #606266; }
.option { padding: 6px 0; border-bottom: 1px dashed #f2f3f5; }
.picker { border: 1px solid #dcdfe6; border-radius: 6px; padding: 8px; color: #303133; margin-bottom: 6px; }
.skip { color: #e6a23c; font-size: 12px; }
.title { font-weight: 600; }
.leave-item { border-bottom: 1px solid #f2f3f5; padding: 8px 0; }
.ok { color: #67c23a; }
</style>
