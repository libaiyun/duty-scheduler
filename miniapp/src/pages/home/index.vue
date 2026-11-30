<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import { ref } from 'vue'

import { api } from '@/api/endpoints'
import { session } from '@/stores/session'

const data = ref<any>(null)
const loading = ref(false)

async function load(): Promise<void> {
  if (!session.access) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  loading.value = true
  try {
    data.value = await api.dashboard()
  } finally {
    loading.value = false
  }
}

function goLog(shiftId: number): void {
  uni.navigateTo({ url: `/pages/log/index?shift_id=${shiftId}` })
}

function goChanges(): void {
  uni.switchTab({ url: '/pages/changes/index' })
}

function goMessages(): void {
  uni.navigateTo({ url: '/pages/messages/index' })
}

onShow(load)
</script>

<template>
  <view>
    <view class="card">
      <view class="row">
        <text class="title">今日值班</text>
        <text class="muted">安全播出 {{ data?.safe_days ?? 0 }} 天</text>
      </view>
      <view v-if="!data?.today_shifts?.length" class="muted">今日暂无排班</view>
      <view v-for="s in data?.today_shifts ?? []" :key="s.duty_shift_id" class="row shift">
        <view>
          <text>{{ s.shift_name }} {{ s.start_time }}-{{ s.end_time }}</text>
          <text class="muted"> · {{ s.person_name }}</text>
        </view>
        <button size="mini" class="primary" @click="goLog(s.duty_shift_id)">填日志</button>
      </view>
    </view>

    <view class="card">
      <text class="title">我的近期班次</text>
      <view v-for="s in data?.my_upcoming ?? []" :key="s.duty_shift_id" class="row shift">
        <text>{{ s.duty_date }} {{ s.shift_name }}</text>
        <text class="muted">{{ s.start_time }}-{{ s.end_time }}</text>
      </view>
    </view>

    <view class="card">
      <text class="title">待办</text>
      <view class="row shift" @click="goChanges">
        <text>待我确认</text>
        <text class="badge">
          {{ (data?.pending?.coverages ?? 0) + (data?.pending?.swaps ?? 0) + (data?.pending?.substitutes ?? 0) }}
        </text>
      </view>
      <view class="row shift" @click="goMessages">
        <text>未读消息</text>
        <text class="badge">{{ data?.unread_messages ?? 0 }}</text>
      </view>
    </view>
  </view>
</template>

<style>
.title { font-weight: 600; }
.shift { padding: 8px 0; border-bottom: 1px solid #f2f3f5; }
.badge { color: #409eff; font-weight: 600; }
</style>
