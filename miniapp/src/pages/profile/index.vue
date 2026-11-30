<script setup lang="ts">
import { computed } from 'vue'

import { session } from '@/stores/session'

const profile = computed(() => session.profile)

function logout(): void {
  session.clear()
  uni.reLaunch({ url: '/pages/login/index' })
}
</script>

<template>
  <view>
    <view class="card">
      <view class="row">
        <text>人员 ID</text><text>{{ profile?.person_id }}</text>
      </view>
      <view class="row">
        <text>角色</text><text>{{ profile?.role }}</text>
      </view>
      <view class="row">
        <text>机房 ID</text><text>{{ profile?.room_id ?? '全站' }}</text>
      </view>
    </view>
    <view class="card">
      <view class="muted">如需更换绑定的账号，请在 Web 端重新生成绑定码，并使用「绑定并登录」。</view>
      <button class="danger" @click="logout">退出登录</button>
    </view>
  </view>
</template>

<style>
button.danger { background: #f56c6c; color: #fff; margin-top: 10px; }
</style>
