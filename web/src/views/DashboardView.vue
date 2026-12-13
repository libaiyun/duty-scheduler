<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { DashboardOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { hm } from '@/utils/time'

const auth = useAuthStore()
const router = useRouter()
const data = ref<DashboardOut | null>(null)
const loading = ref(false)

const markLabel: Record<string, string> = { none: '', swap: '换', cover: '顶', substitute: '代' }

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await api.dashboard()
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title"><h3>今日值班</h3></div>
    <el-row :gutter="12">
      <el-col :xs="24" :md="16">
        <el-card>
          <div v-if="data && !data.room_id" class="empty">
            当前为管理员账号，未绑定固定机房；机房值班请使用机房主任账号查看，或在排班日历中查看全部排班。
          </div>
          <div v-else-if="!data?.today_shifts.length" class="empty">今日暂无排班</div>
          <div v-for="item in data?.today_shifts" :key="item.duty_shift_id" class="shift-row">
            <el-tag effect="plain">{{ item.shift_name }}</el-tag>
            <span class="time">{{ hm(item.start_time) }} - {{ item.end_time <= item.start_time ? '次日' : '' }}{{ hm(item.end_time) }}</span>
            <span class="person">{{ item.person_name ?? '未指派' }}</span>
            <el-tag v-if="item.mark !== 'none'" type="warning" size="small">{{ markLabel[item.mark] }}</el-tag>
            <el-tag v-if="item.status === 'leave_pending'" type="danger" size="small">请假中·待顶班</el-tag>
            <el-tag v-if="item.status === 'conflict'" type="danger" size="small">冲突</el-tag>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="8">
        <el-card class="stat">
          <div class="num">{{ data?.safe_days ?? 0 }}</div>
          <div class="label">安全播出天数</div>
        </el-card>
        <el-card class="stat">
          <div class="num">{{ data?.unread_messages ?? 0 }}</div>
          <div class="label">未读消息</div>
          <el-button text type="primary" @click="router.push('/messages')">查看</el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="12" style="margin-top: 12px">
      <el-col :xs="24" :md="12">
        <el-card>
          <template #header>我的近期班次</template>
          <el-table :data="data?.my_upcoming ?? []" size="small">
            <el-table-column prop="duty_date" label="日期" width="110" />
            <el-table-column prop="shift_name" label="班次" />
            <el-table-column label="时间">
              <template #default="{ row }">{{ hm(row.start_time) }} - {{ row.end_time <= row.start_time ? '次日' : '' }}{{ hm(row.end_time) }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card>
          <template #header>待办</template>
          <div class="todo" @click="router.push('/changes')">
            <span>待我确认（顶班/换班/代班）</span>
            <b>{{ (data?.pending.coverages ?? 0) + (data?.pending.swaps ?? 0) + (data?.pending.substitutes ?? 0) }}</b>
          </div>
          <div v-if="auth.isDirector && data?.pending.leaves !== undefined" class="todo" @click="router.push('/approval')">
            <span>待审批请假</span><b>{{ data.pending.leaves }}</b>
          </div>
          <div v-if="auth.isDirector && data?.pending.leave_pending !== undefined" class="todo" @click="router.push('/approval')">
            <span>待顶班班次</span><b>{{ data.pending.leave_pending }}</b>
          </div>
          <div v-if="data?.pending.conflicts !== undefined" class="todo" @click="router.push('/roster')">
            <span>排班冲突待处理</span><b>{{ data.pending.conflicts }}</b>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.shift-row { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.time { color: #606266; font-size: 13px; }
.person { flex: 1; }
.stat { text-align: center; margin-bottom: 12px; }
.num { font-size: 30px; font-weight: 700; color: #409eff; }
.label { color: #909399; font-size: 13px; }
.todo { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px dashed #ebeef5; cursor: pointer; }
.empty { color: #909399; padding: 12px 0; }
</style>
