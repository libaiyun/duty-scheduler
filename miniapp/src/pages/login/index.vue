<script setup lang="ts">
import { ref } from 'vue'

import { session, type Profile } from '@/stores/session'
import { request } from '@/utils/request'

const code = ref('')
const loading = ref(false)
const status = ref<'idle' | 'unbound' | 'ok'>('idle')

interface LoginOut {
  status: string
  access_token?: string
  refresh_token?: string
  person_id?: number
  role?: string
  room_id?: number | null
}

async function launch(): Promise<void> {
  loading.value = true
  try {
    const data = await request<LoginOut>('/auth/miniapp/login', { method: 'POST', auth: false })
    if (data.status === 'ok' && data.access_token) {
      enter(data)
    } else {
      status.value = 'unbound'
    }
  } finally {
    loading.value = false
  }
}

async function bind(): Promise<void> {
  if (code.value.length !== 6) {
    uni.showToast({ title: '请输入 6 位绑定码', icon: 'none' })
    return
  }
  loading.value = true
  try {
    const data = await request<LoginOut>('/auth/miniapp/bind', { method: 'POST', data: { code: code.value }, auth: false })
    if (data.status === 'ok' && data.access_token) enter(data)
  } finally {
    loading.value = false
  }
}

function enter(data: LoginOut): void {
  session.setTokens(data.access_token!, data.refresh_token!)
  const profile: Profile = {
    person_id: data.person_id!, name: '', role: data.role!, room_id: data.room_id ?? null,
  }
  session.setProfile(profile)
  status.value = 'ok'
  uni.switchTab({ url: '/pages/home/index' })
}
</script>

<template>
  <view class="wrap">
    <view class="brand">值班管理系统</view>
    <view class="card">
      <view class="muted">首次使用请在 Web 端「个人中心 → 绑定小程序」生成 6 位绑定码。</view>
      <input v-model="code" class="code-input" maxlength="6" type="number" placeholder="请输入绑定码" />
      <button class="primary" :loading="loading" @click="bind">绑定并登录</button>
      <button class="ghost" :loading="loading" @click="launch">我已绑定，直接登录</button>
    </view>
  </view>
</template>

<style>
.wrap { padding: 60px 0; }
.brand { text-align: center; font-size: 22px; font-weight: 600; margin-bottom: 30px; color: #1f2d3d; }
.code-input { border: 1px solid #dcdfe6; border-radius: 8px; padding: 10px; margin: 16px 0; text-align: center; letter-spacing: 8px; font-size: 20px; }
button { margin-top: 10px; }
.ghost { background: #f0f2f5; color: #606266; }
</style>
