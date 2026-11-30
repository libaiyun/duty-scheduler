<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import { ref } from 'vue'

import { api } from '@/api/endpoints'

const rows = ref<any[]>([])

async function load(): Promise<void> {
  rows.value = await api.messages()
}

async function readAll(): Promise<void> {
  await api.readAll()
  uni.showToast({ title: '全部已读' })
  await load()
}

onShow(load)
</script>

<template>
  <view>
    <view class="card row">
      <text>共 {{ rows.length }} 条</text>
      <button size="mini" @click="readAll">全部已读</button>
    </view>
    <view v-for="m in rows" :key="m.id" class="card">
      <view class="row">
        <text class="title">{{ m.title }}</text>
        <text class="muted">{{ m.is_read ? '已读' : '未读' }}</text>
      </view>
      <view class="muted">{{ m.content }}</view>
    </view>
    <view v-if="!rows.length" class="card muted">暂无消息</view>
  </view>
</template>

<style>
.title { font-weight: 600; }
</style>
