<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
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
const WEEK = '日一二三四五六'

const clock = ref('')
const tick = ref(Date.now())
let timer: number | undefined

function refreshClock(): void {
  const d = new Date()
  const p = (n: number): string => String(n).padStart(2, '0')
  clock.value = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} 星期${WEEK[d.getDay()]} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
  tick.value = Date.now()
}

function fmtSpan(ms: number): string {
  if (ms <= 0) return '即将'
  const total = Math.floor(ms / 60000)
  const days = Math.floor(total / 1440)
  const hours = Math.floor((total % 1440) / 60)
  const mins = total % 60
  if (days > 0) return `${days} 天 ${hours} 小时`
  if (hours > 0) return `${hours} 小时 ${mins} 分`
  return `${mins} 分钟`
}

function parseAt(iso: string): number {
  return new Date(iso).getTime()
}

const dutyState = computed(() => {
  const d = data.value
  if (!d) return null
  if (d.on_duty) {
    return {
      on: true,
      title: `值班中 · ${d.on_duty.shift_name}`,
      detail: `${hm(d.on_duty.start_time)} - ${hm(d.on_duty.end_time)}`,
      countdown: `距交接还有 ${fmtSpan(parseAt(d.on_duty.end_at) - tick.value)}`,
    }
  }
  if (d.next_shift) {
    return {
      on: false,
      title: `未值班 · 下个班次 ${d.next_shift.duty_date.slice(5)} ${d.next_shift.shift_name}`,
      detail: `${hm(d.next_shift.start_time)} - ${hm(d.next_shift.end_time)}`,
      countdown: `还有 ${fmtSpan(parseAt(d.next_shift.start_at) - tick.value)} 开始`,
    }
  }
  return { on: false, title: '近期暂无我的排班', detail: '', countdown: '' }
})

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await api.dashboard()
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  refreshClock()
  timer = window.setInterval(refreshClock, 1000)
  void load()
})
onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <div class="title-left">
        <h3>今日值班</h3>
      </div>
      <div class="title-right">
        <span class="clock">{{ clock }}</span>
        <span v-if="data?.weather" class="weather">
          {{ data.weather.city }} {{ data.weather.text }} {{ data.weather.temp }}°C
        </span>
      </div>
    </div>

    <el-card class="duty-card">
      <div class="duty-main">
        <el-tag v-if="dutyState?.on" type="success" effect="dark">值班中</el-tag>
        <el-tag v-else type="info" effect="plain">未值班</el-tag>
        <div class="duty-info">
          <div class="duty-title">{{ dutyState?.title }}</div>
          <div class="duty-detail">{{ dutyState?.detail }}</div>
        </div>
        <div class="duty-count">{{ dutyState?.countdown }}</div>
      </div>
      <div class="quick">
        <el-button size="small" @click="router.push('/logs')">填写日志</el-button>
        <el-button size="small" @click="router.push('/swaps/apply')">发起换班</el-button>
        <el-button v-if="auth.isOperator" size="small" @click="router.push('/leaves/apply')">请假</el-button>
        <el-button size="small" @click="router.push('/changes')">变更中心</el-button>
      </div>
    </el-card>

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
            <span class="person">{{ item.person_name || '未指派' }}</span>
            <span v-if="item.mark !== 'none' && item.original_person_name && item.original_person_name !== item.person_name" class="origin">
              原 {{ item.original_person_name }}
            </span>
            <el-tag v-if="item.mark !== 'none'" type="warning" size="small">{{ markLabel[item.mark] }}</el-tag>
            <el-tag v-if="item.status === 'leave_pending'" type="danger" size="small">请假中·待顶班</el-tag>
            <el-tag v-if="item.status === 'conflict'" type="danger" size="small">冲突</el-tag>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="8">
        <el-card class="stat">
          <div class="num">{{ data?.safe_days ?? 0 }}</div>
          <div class="label">连续平安天数</div>
        </el-card>
        <el-card class="stat">
          <div class="num">{{ data?.unread_messages ?? 0 }}</div>
          <div class="label">未读消息</div>
          <el-button text type="primary" @click="router.push('/messages')">查看</el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="12" style="margin-top: 12px">
      <el-col v-for="block in [
        { key: 'prev', label: '上一班', item: data?.prev_shift },
        { key: 'now', label: '当班', item: data?.room_now?.[0] },
        { key: 'next', label: '下一班', item: data?.next_room_shift },
      ]" :key="block.key" :xs="24" :md="8">
        <el-card class="neighbor">
          <div class="neighbor-head">{{ block.label }}</div>
          <template v-if="block.item">
            <div class="neighbor-title">
              {{ block.item.duty_date.slice(5) }} {{ block.item.shift_name }}
              <el-tag v-if="block.item.mark !== 'none'" size="small" type="warning">{{ markLabel[block.item.mark] }}</el-tag>
            </div>
            <div class="neighbor-line">{{ hm(block.item.start_time) }} - {{ hm(block.item.end_time) }}</div>
            <div class="neighbor-line">
              {{ block.item.person_name || '未指派' }}
              <span v-if="block.item.mark !== 'none' && block.item.original_person_name && block.item.original_person_name !== block.item.person_name" class="origin">
                （原 {{ block.item.original_person_name }}）
              </span>
            </div>
          </template>
          <div v-else class="empty">暂无</div>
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

    <el-card class="log-card">
      <template #header>
        <div class="log-head">
          <span>近期值班日志</span>
          <el-button text type="primary" size="small" @click="router.push('/logs')">查看全部</el-button>
        </div>
      </template>
      <div v-if="!data?.recent_logs.length" class="empty">暂无值班日志</div>
      <div v-for="log in data?.recent_logs" :key="log.id" class="log-row">
        <span class="log-date">{{ log.duty_date.slice(5) }}</span>
        <el-tag size="small" effect="plain">{{ log.shift_name }}</el-tag>
        <span class="log-author">{{ log.author_name }}</span>
        <el-tag size="small" :type="log.has_broadcast_incident ? 'danger' : 'success'">
          {{ log.has_broadcast_incident ? '有播出事件' : '正常' }}
        </el-tag>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.title-right { display: flex; align-items: center; gap: 12px; }
.clock { color: #606266; font-size: 13px; }
.weather { color: #409eff; font-size: 13px; }
.duty-card { margin-bottom: 12px; }
.duty-main { display: flex; align-items: center; gap: 12px; }
.duty-info { flex: 1; }
.duty-title { font-size: 16px; font-weight: 600; }
.duty-detail { color: #909399; font-size: 13px; margin-top: 2px; }
.duty-count { color: #409eff; font-weight: 600; }
.quick { margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; }
.shift-row { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.time { color: #606266; font-size: 13px; }
.person { flex: 1; }
.origin { color: #909399; font-size: 12px; }
.stat { text-align: center; margin-bottom: 12px; }
.num { font-size: 30px; font-weight: 700; color: #409eff; }
.label { color: #909399; font-size: 13px; }
.neighbor { margin-bottom: 8px; }
.neighbor-head { color: #909399; font-size: 13px; }
.neighbor-title { font-weight: 600; margin-top: 6px; display: flex; align-items: center; gap: 6px; }
.neighbor-line { color: #606266; font-size: 13px; margin-top: 4px; }
.todo { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px dashed #ebeef5; cursor: pointer; }
.log-card { margin-top: 12px; }
.log-head { display: flex; justify-content: space-between; align-items: center; }
.log-row { display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px dashed #ebeef5; }
.log-date { color: #909399; font-size: 13px; }
.log-author { color: #606266; font-size: 13px; }
.empty { color: #909399; padding: 12px 0; }
</style>
