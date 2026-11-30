<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { MessageOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const rows = ref<MessageOut[]>([])
const unreadOnly = ref(false)

async function load(): Promise<void> {
  rows.value = await api.messages(unreadOnly.value)
}

function jump(row: MessageOut): void {
  if (row.ref_type === 'leave') {
    router.push(auth.isDirector ? '/approval' : '/leaves')
  } else if (['swap', 'substitute', 'coverage'].includes(row.ref_type ?? '')) {
    router.push('/changes')
  }
}

async function read(row: MessageOut): Promise<void> {
  if (!row.is_read) {
    await api.readMessage(row.id)
    await load()
  }
  jump(row)
}

async function readAll(): Promise<void> {
  await api.readAllMessages()
  ElMessage.success('已全部标为已读')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>消息中心</h3>
      <div>
        <el-switch v-model="unreadOnly" active-text="仅未读" @change="load" />
        <el-button style="margin-left: 12px" @click="readAll">全部已读</el-button>
      </div>
    </div>
    <el-card v-for="m in rows" :key="m.id" class="msg" :class="{ unread: !m.is_read }" @click="read(m)">
      <div class="head">
        <b>{{ m.title }}</b>
        <span>{{ new Date(m.created_at).toLocaleString() }}</span>
      </div>
      <div class="body">{{ m.content }}</div>
    </el-card>
    <el-empty v-if="!rows.length" description="暂无消息" />
  </div>
</template>

<style scoped>
.msg { margin-bottom: 10px; cursor: pointer; }
.msg.unread { border-left: 3px solid #409eff; }
.head { display: flex; justify-content: space-between; font-size: 14px; }
.head span { color: #909399; font-size: 12px; }
.body { color: #606266; font-size: 13px; margin-top: 6px; }
</style>
