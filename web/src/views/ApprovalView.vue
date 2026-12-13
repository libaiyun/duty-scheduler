<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import { LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

type ChipKey = 'pending' | 'awaiting' | 'withdraw' | 'done'

const router = useRouter()
const rows = ref<LeaveOut[]>([])
const loading = ref(false)
const tab = ref<ChipKey>('pending')

const chips: { key: ChipKey; label: string }[] = [
  { key: 'pending', label: '待审批' },
  { key: 'awaiting', label: '待顶班' },
  { key: 'withdraw', label: '撤回待处理' },
  { key: 'done', label: '已处理' },
]

const counts = computed<Record<ChipKey, number>>(() => ({
  pending: rows.value.filter((r) => r.status === 'pending').length,
  awaiting: rows.value.filter((r) => r.status === 'awaiting_coverage').length,
  withdraw: rows.value.filter((r) => r.status === 'withdraw_pending').length,
  done: rows.value.filter((r) => ['approved', 'rejected', 'withdrawn', 'voided'].includes(r.status)).length,
}))

const filtered = computed(() => {
  if (tab.value === 'pending') return rows.value.filter((r) => r.status === 'pending')
  if (tab.value === 'awaiting') {
    return rows.value.filter((r) => r.status === 'awaiting_coverage')
  }
  if (tab.value === 'withdraw') {
    return rows.value.filter((r) => r.status === 'withdraw_pending')
  }
  return rows.value.filter((r) => ['approved', 'rejected', 'withdrawn', 'voided'].includes(r.status))
})

const emptyText = computed(() => {
  if (tab.value === 'pending') return '暂无待审批请假'
  if (tab.value === 'awaiting') return '暂无待顶班请假'
  if (tab.value === 'withdraw') return '暂无待处理的撤回申请'
  return '暂无已处理请假'
})

function fmt(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

function open(row: LeaveOut): void {
  router.push({ name: 'leave-detail', params: { id: row.id } })
}

async function quickReject(row: LeaveOut): Promise<void> {
  const { value } = await ElMessageBox.prompt('请输入驳回原因（必填）', '驳回请假', {
    inputType: 'textarea',
    inputValidator: (v: string) => (v && v.trim() ? true : '请填写驳回原因'),
  })
  await api.rejectLeave(row.id, value.trim())
  ElMessage.success('已驳回')
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="page-title"><h3>审批与顶班</h3></div>

    <div class="chips">
      <button v-for="c in chips" :key="c.key" class="chip" :class="{ active: tab === c.key }"
              @click="tab = c.key">
        {{ c.label }}<b>{{ counts[c.key] }}</b>
      </button>
    </div>

    <el-table :data="filtered" class="desktop" @row-click="open">
      <el-table-column prop="id" label="单号" width="70" />
      <el-table-column prop="person_name" label="申请人" width="100" />
      <el-table-column label="日期范围" width="200">
        <template #default="{ row }">{{ row.date_from }} ~ {{ row.date_to }}</template>
      </el-table-column>
      <el-table-column label="班次进度" width="110">
        <template #default="{ row }">{{ row.covered_shifts }}/{{ row.total_shifts }}</template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="提交时间" width="150">
        <template #default="{ row }">{{ fmt(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" text type="danger" @click.stop="quickReject(row)">
            驳回
          </el-button>
          <el-button text type="primary" @click.stop="open(row)">
            {{ row.status === 'withdraw_pending' ? '处理撤回' : '查看详情' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="mobile">
      <el-card v-for="row in filtered" :key="row.id" class="leave-card" @click="open(row)">
        <div class="card-head">
          <b>{{ row.person_name }}</b>
          <el-tag size="small" :type="LEAVE_STATUS_TAG[row.status] ?? 'info'">{{ leaveStatusText(row.status) }}</el-tag>
        </div>
        <div class="card-line">{{ row.date_from }} ~ {{ row.date_to }}</div>
        <div class="card-line">班次进度 {{ row.covered_shifts }}/{{ row.total_shifts }}</div>
        <div class="card-line muted">提交 {{ fmt(row.created_at) }}</div>
        <div v-if="row.status === 'pending'" class="card-ops">
          <el-button size="small" type="danger" @click.stop="quickReject(row)">驳回</el-button>
        </div>
      </el-card>
    </div>

    <el-empty v-if="!filtered.length" :description="emptyText" />
  </div>
</template>

<style scoped>
.chips { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.chip { border: 1px solid #dcdfe6; background: #fff; border-radius: 16px; padding: 4px 14px;
  font-size: 13px; color: #606266; cursor: pointer; }
.chip b { margin-left: 6px; color: #909399; }
.chip.active { border-color: #409eff; color: #409eff; background: #ecf5ff; }
.chip.active b { color: #409eff; }
.desktop :deep(.el-table__row) { cursor: pointer; }
.mobile { display: none; }
.leave-card { margin-bottom: 10px; cursor: pointer; }
.card-head { display: flex; align-items: center; justify-content: space-between; }
.card-line { font-size: 13px; color: #606266; margin-top: 4px; }
.card-line.muted { color: #909399; font-size: 12px; }
.card-ops { margin-top: 8px; }
@media (max-width: 768px) {
  .desktop { display: none; }
  .mobile { display: block; }
}
</style>
