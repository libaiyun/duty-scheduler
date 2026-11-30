<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import { computed, ref } from 'vue'

import { api } from '@/api/endpoints'
import { session } from '@/stores/session'

const swaps = ref<any[]>([])
const substitutes = ref<any[]>([])
const coverages = ref<any[]>([])

const myId = computed(() => session.profile?.person_id ?? 0)
const pendingSwaps = computed(() => swaps.value.filter((s) => s.status === 'pending' && s.target_id === myId.value))
const pendingSubs = computed(() => substitutes.value.filter((s) => s.status === 'pending' && s.substitute_id === myId.value))
const pendingCovs = computed(() => coverages.value.filter((c) => c.status === 'pending' && c.assignee_id === myId.value))

async function load(): Promise<void> {
  swaps.value = await api.swaps()
  substitutes.value = await api.substitutes()
  coverages.value = await api.myCoverages()
}

async function act(kind: 'swap' | 'sub', id: number, action: 'confirm' | 'reject'): Promise<void> {
  if (kind === 'swap') await (action === 'confirm' ? api.confirmSwap(id) : api.rejectSwap(id))
  else await (action === 'confirm' ? api.confirmSubstitute(id) : api.rejectSubstitute(id))
  uni.showToast({ title: '已处理' })
  await load()
}

async function actCoverage(id: number, action: 'confirm' | 'reject'): Promise<void> {
  await (action === 'confirm' ? api.confirmCoverage(id) : api.rejectCoverage(id))
  uni.showToast({ title: '已处理' })
  await load()
}

onShow(load)
</script>

<template>
  <view>
    <view class="card">
      <text class="title">顶班待确认</text>
      <view v-for="c in pendingCovs" :key="c.id" class="row item">
        <text>班次 #{{ c.duty_shift_id }}</text>
        <view>
          <button size="mini" class="primary" @click="actCoverage(c.id, 'confirm')">确认</button>
          <button size="mini" @click="actCoverage(c.id, 'reject')">拒绝</button>
        </view>
      </view>
      <view v-if="!pendingCovs.length" class="muted">暂无</view>
    </view>

    <view class="card">
      <text class="title">换班待确认</text>
      <view v-for="s in pendingSwaps" :key="s.id" class="row item">
        <text>换班 #{{ s.id }}</text>
        <view>
          <button size="mini" class="primary" @click="act('swap', s.id, 'confirm')">确认</button>
          <button size="mini" @click="act('swap', s.id, 'reject')">拒绝</button>
        </view>
      </view>
      <view v-if="!pendingSwaps.length" class="muted">暂无</view>
    </view>

    <view class="card">
      <text class="title">代班待确认</text>
      <view v-for="s in pendingSubs" :key="s.id" class="row item">
        <text>代班 #{{ s.id }}</text>
        <view>
          <button size="mini" class="primary" @click="act('sub', s.id, 'confirm')">确认</button>
          <button size="mini" @click="act('sub', s.id, 'reject')">拒绝</button>
        </view>
      </view>
      <view v-if="!pendingSubs.length" class="muted">暂无</view>
    </view>
  </view>
</template>

<style>
.title { font-weight: 600; }
.item { padding: 8px 0; border-bottom: 1px solid #f2f3f5; }
button { margin-left: 6px; }
</style>
