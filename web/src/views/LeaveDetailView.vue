<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { Candidate, LeaveDetail, ShiftCandidates } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { EVENT_TEXT, LEAVE_STATUS_TAG, leaveStatusText } from '@/utils/leave'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const id = computed(() => Number(route.params.id))
const detail = ref<LeaveDetail | null>(null)
const candidates = ref<ShiftCandidates[]>([])
const loading = ref(false)
const busy = ref(false)
const chosen = ref<Record<number, number | null>>({})
const bulkAssignee = ref<number | null>(null)
const rejectVisible = ref(false)
const rejectReason = ref('')
const justSubmitted = computed(() => route.query.submitted === '1')

const status = computed(() => detail.value?.status ?? '')
const isApplicant = computed(() => detail.value?.person_id === auth.user?.id)
const isDirector = computed(() => auth.isDirector)
const canAssign = computed(() => isDirector.value && ['pending', 'awaiting_coverage'].includes(status.value))
const candidateMap = computed(() => new Map(candidates.value.map((c) => [c.duty_shift_id, c])))
const bulkCandidates = computed<Candidate[]>(() => {
  const map = new Map<number, Candidate>()
  for (const group of candidates.value) {
    for (const c of group.candidates) {
      const prev = map.get(c.person_id)
      if (!prev) map.set(c.person_id, { ...c })
      else if (c.conflict) prev.conflict = true
    }
  }
  return [...map.values()]
})
const pendingCount = computed(() =>
  detail.value ? detail.value.total_shifts - detail.value.covered_shifts : 0,
)

const stepActive = computed(() => {
  if (status.value === 'approved') return 3
  if (['awaiting_coverage', 'withdraw_pending'].includes(status.value)) return 2
  return 1
})
const stepStatus = computed(() =>
  ['rejected', 'withdrawn', 'voided'].includes(status.value) ? 'error' : 'process',
)

function fmtDate(value: string): string {
  return dayjs(value).format('YYYY-MM-DD')
}
function fmtTime(value: string | null): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm') : ''
}
function itemStatus(item: LeaveDetail['items'][number]): {
  text: string
  type: 'success' | 'warning' | 'danger' | 'info'
} {
  if (item.started && !item.coverage_status) return { text: '已开始', type: 'info' }
  if (!item.coverage_status) return { text: '未指派', type: 'info' }
  if (item.coverage_status === 'effective') return { text: '已确认', type: 'success' }
  if (item.coverage_status === 'rejected') return { text: '被拒绝', type: 'danger' }
  if (item.coverage_status === 'revoked') return { text: '已撤销', type: 'info' }
  return { text: '待确认', type: 'warning' }
}
function canOperateItem(item: LeaveDetail['items'][number]): boolean {
  return !item.started && item.coverage_status !== 'effective'
}

async function load(): Promise<void> {
  loading.value = true
  try {
    detail.value = await api.leaveDetail(id.value)
    chosen.value = {}
    candidates.value = canAssign.value ? await api.coverageCandidates(id.value) : []
  } finally {
    loading.value = false
  }
}

async function run(fn: () => Promise<unknown>, message: string): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    await fn()
    ElMessage.success(message)
    await load()
  } finally {
    busy.value = false
  }
}

async function assign(item: LeaveDetail['items'][number]): Promise<void> {
  if (busy.value) return
  const personId = chosen.value[item.duty_shift_id]
  if (!personId) {
    ElMessage.warning('请先选择顶班人')
    return
  }
  busy.value = true
  try {
    const result = await api.batchAssign(id.value, [{ duty_shift_id: item.duty_shift_id, assignee_id: personId }])
    if (result.failed.length) {
      ElMessage.warning(result.failed.map((f) => `${f.duty_date ?? ''} ${f.shift_name ?? ''}：${f.reason}`).join('；'))
    } else {
      ElMessage.success('已指派，等待顶班人确认')
    }
    await load()
  } finally {
    busy.value = false
  }
}

async function assignAll(): Promise<void> {
  if (busy.value) return
  if (!bulkAssignee.value) {
    ElMessage.warning('请先选择顶班人')
    return
  }
  const assignments = (detail.value?.items ?? [])
    .filter((i) => !i.started
      && (!i.coverage_id || ['rejected', 'revoked'].includes(i.coverage_status ?? '')))
    .map((i) => ({ duty_shift_id: i.duty_shift_id, assignee_id: bulkAssignee.value as number }))
  if (!assignments.length) {
    ElMessage.info('没有待指派的班次')
    return
  }
  busy.value = true
  try {
    const result = await api.batchAssign(id.value, assignments)
    if (result.failed.length) {
      ElMessage.warning(result.failed.map((f) => `${f.duty_date ?? ''} ${f.shift_name ?? ''}：${f.reason}`).join('；'))
    } else {
      ElMessage.success('已批量指派')
    }
    await load()
  } finally {
    busy.value = false
  }
}

async function reassign(item: LeaveDetail['items'][number]): Promise<void> {
  const personId = chosen.value[item.duty_shift_id]
  if (!personId || !item.coverage_id) {
    ElMessage.warning('请先选择新的顶班人')
    return
  }
  await run(() => api.reassign(item.coverage_id as number, personId), '已改派')
}

async function force(item: LeaveDetail['items'][number]): Promise<void> {
  if (!item.coverage_id) return
  await ElMessageBox.confirm('强制生效后顶班立即落地，确认？', '强制生效')
  await run(() => api.forceCoverage(item.coverage_id as number), '已强制生效')
}

async function revoke(item: LeaveDetail['items'][number]): Promise<void> {
  if (!item.coverage_id) return
  await ElMessageBox.confirm('撤销后该班次回到待指派，确认？', '撤销顶班')
  await run(() => api.revokeCoverage(item.coverage_id as number), '已撤销顶班')
}

async function withdraw(): Promise<void> {
  if (status.value === 'pending') {
    await ElMessageBox.confirm('确认撤回该请假？', '撤回请假')
    await run(() => api.withdrawLeave(id.value), '已撤回')
    return
  }
  await ElMessageBox.confirm('撤回需主任同意，确认提交撤回申请？', '申请撤回')
  await run(() => api.withdrawLeave(id.value), '撤回申请已提交')
}

async function agreeWithdraw(): Promise<void> {
  await ElMessageBox.confirm('同意后未开始班次将全部回退，确认？', '同意撤回')
  await run(() => api.agreeWithdrawLeave(id.value), '已同意撤回')
}

async function rejectWithdraw(): Promise<void> {
  await ElMessageBox.confirm('拒绝后请假继续有效，确认？', '拒绝撤回')
  await run(() => api.rejectWithdrawLeave(id.value), '已拒绝撤回')
}

async function cancelWithdraw(): Promise<void> {
  await run(() => api.cancelWithdrawLeave(id.value), '已撤销撤回申请')
}

async function voidLeave(): Promise<void> {
  await ElMessageBox.confirm('作废后未开始班次将回退，确认？', '作废请假')
  await run(() => api.voidLeave(id.value), '已作废')
}

async function submitReject(): Promise<void> {
  const reason = rejectReason.value.trim()
  if (!reason) {
    ElMessage.warning('请填写驳回原因')
    return
  }
  await run(() => api.rejectLeave(id.value, reason), '已驳回')
  rejectVisible.value = false
  rejectReason.value = ''
}

onMounted(load)
</script>

<template>
  <div v-loading="loading" class="page">
    <div class="topbar">
      <el-button text @click="router.back()">← 返回</el-button>
      <span class="title">请假单 #{{ id }}</span>
      <el-tag v-if="detail" :type="LEAVE_STATUS_TAG[status] ?? 'info'">{{ leaveStatusText(status) }}</el-tag>
      <span v-if="detail" class="progress">已顶班 {{ detail.covered_shifts }}/{{ detail.total_shifts }}</span>
    </div>

    <el-alert v-if="justSubmitted" type="success" :closable="false" show-icon
              title="已提交，等待主任审批" class="notice" />

    <el-steps :active="stepActive" :status="stepStatus" align-center finish-status="success" class="steps">
      <el-step title="提交" />
      <el-step title="审批 / 顶班" />
      <el-step title="生效" />
    </el-steps>

    <div v-if="detail" class="grid">
      <el-card class="card">
        <template #header>班次明细</template>
        <div v-for="item in detail.items" :key="item.duty_shift_id" class="shift-row">
          <div class="shift-main">
            <div class="shift-title">{{ fmtDate(item.duty_date) }} {{ item.shift_name }}</div>
            <div class="shift-time">{{ item.start_time }} - {{ item.end_time }}</div>
            <div class="shift-status">
              <el-tag size="small" :type="itemStatus(item).type">{{ itemStatus(item).text }}</el-tag>
              <span v-if="item.assignee_name" class="assignee">顶班：{{ item.assignee_name }}</span>
              <span v-if="item.forced" class="forced">强制</span>
              <span v-if="item.started && item.coverage_status !== 'effective'" class="started-hint">
                班次已开始，不可再变更
              </span>
            </div>
          </div>
          <div v-if="canAssign && canOperateItem(item)" class="shift-ops">
            <el-select v-model="chosen[item.duty_shift_id]" size="small" placeholder="选择顶班人" style="width: 210px">
              <el-option
                v-for="c in candidateMap.get(item.duty_shift_id)?.candidates ?? []"
                :key="c.person_id"
                :label="`${c.name}（30天${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
                :value="c.person_id"
                :disabled="c.conflict"
              />
            </el-select>
            <el-button v-if="['rejected', 'revoked'].includes(item.coverage_status ?? '')" size="small" type="primary"
                       :loading="busy" @click="reassign(item)">改派</el-button>
            <el-button v-else-if="!item.coverage_status" size="small" type="primary"
                       :loading="busy" @click="assign(item)">指派</el-button>
            <el-button v-if="item.coverage_status === 'pending'" size="small" type="warning"
                       :loading="busy" @click="force(item)">强制生效</el-button>
            <el-button v-if="item.coverage_status === 'pending'" size="small"
                       :loading="busy" @click="reassign(item)">改派</el-button>
            <el-button v-if="item.coverage_status === 'effective'" size="small" type="danger"
                       :loading="busy" @click="revoke(item)">撤销顶班</el-button>
          </div>
        </div>

        <div v-if="canAssign && detail.covered_shifts < detail.total_shifts" class="bulk">
          <span class="bulk-label">其余班次都指派给</span>
          <el-select v-model="bulkAssignee" size="small" placeholder="选择顶班人" style="width: 210px">
            <el-option
              v-for="c in bulkCandidates"
              :key="c.person_id"
              :label="`${c.name}（30天${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
              :value="c.person_id"
              :disabled="c.conflict"
            />
          </el-select>
          <el-button size="small" type="primary" :loading="busy" @click="assignAll">批量指派</el-button>
        </div>
      </el-card>

      <div class="side">
        <el-card class="card">
          <template #header>基本信息</template>
          <div class="info-row"><span>申请人</span><b>{{ detail.person_name }}</b></div>
          <div class="info-row"><span>类型</span><b>{{ detail.leave_type }}</b></div>
          <div class="info-row"><span>起止</span><b>{{ fmtDate(detail.date_from) }} ~ {{ fmtDate(detail.date_to) }}</b></div>
          <div class="info-row"><span>原因</span><b>{{ detail.reason }}</b></div>
          <div class="info-row"><span>提交</span><b>{{ fmtTime(detail.created_at) }}</b></div>
          <el-alert v-if="detail.reject_reason" type="error" :closable="false" show-icon
                    :title="`驳回原因：${detail.reject_reason}`" class="reject-note" />

          <div class="actions">
            <template v-if="isApplicant">
              <el-button v-if="status === 'pending'" type="danger" :loading="busy" @click="withdraw">撤回</el-button>
              <el-button v-else-if="['awaiting_coverage', 'approved'].includes(status)" :loading="busy"
                         @click="withdraw">申请撤回</el-button>
              <el-button v-else-if="status === 'withdraw_pending'" :loading="busy" @click="cancelWithdraw">
                撤销撤回申请
              </el-button>
              <span v-if="status === 'withdraw_pending'" class="hint">等待主任处理</span>
            </template>
            <template v-if="isDirector">
              <el-button v-if="status === 'pending'" type="danger" :loading="busy" @click="rejectVisible = true">
                驳回
              </el-button>
              <el-button v-if="['awaiting_coverage', 'approved'].includes(status)" type="warning"
                         :loading="busy" @click="voidLeave">作废</el-button>
              <template v-if="status === 'withdraw_pending'">
                <el-button type="primary" :loading="busy" @click="agreeWithdraw">同意撤回</el-button>
                <el-button :loading="busy" @click="rejectWithdraw">拒绝撤回</el-button>
              </template>
            </template>
            <span v-if="status === 'approved'" class="hint">全部班次已顶班</span>
            <span v-else-if="['pending', 'awaiting_coverage'].includes(status) && pendingCount > 0 && !canAssign"
                  class="hint">还剩 {{ pendingCount }} 个班次待指派</span>
          </div>
        </el-card>

        <el-card class="card">
          <template #header>时间线</template>
          <div v-if="!detail.events.length" class="empty">暂无记录</div>
          <div v-for="e in detail.events" :key="e.id" class="event">
            <div class="event-title">
              {{ EVENT_TEXT[e.type] ?? e.type }}
              <span v-if="e.actor_name" class="event-actor">{{ e.actor_name }}</span>
            </div>
            <div v-if="e.note" class="event-note">{{ e.note }}</div>
            <div class="event-time">{{ fmtTime(e.created_at) }}</div>
          </div>
        </el-card>
      </div>
    </div>

    <el-dialog v-model="rejectVisible" title="驳回请假" width="420px">
      <el-input v-model="rejectReason" type="textarea" :rows="3" maxlength="200" show-word-limit
                placeholder="请填写驳回原因（必填）" />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="busy" @click="submitReject">确认驳回</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page { padding: 16px; }
.topbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.title { font-size: 16px; font-weight: 700; }
.progress { color: #606266; font-size: 13px; }
.notice { margin-bottom: 12px; }
.steps { background: #fff; border: 1px solid #ebeef5; border-radius: 8px; padding: 14px 8px; margin-bottom: 12px; }
.grid { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 12px; align-items: start; }
.side { display: flex; flex-direction: column; gap: 12px; }
.card { width: 100%; }
.shift-row { display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-bottom: 1px dashed #ebeef5; flex-wrap: wrap; }
.shift-title { font-weight: 600; font-size: 14px; }
.shift-time { color: #909399; font-size: 12px; margin-top: 2px; }
.shift-status { display: flex; align-items: center; gap: 8px; margin-top: 6px; font-size: 12px; }
.assignee { color: #606266; }
.forced { color: #e6a23c; }
.started-hint { color: #e6a23c; }
.shift-ops { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.bulk { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 14px;
  padding-top: 12px; border-top: 1px solid #f2f6fc; }
.bulk-label { font-size: 12px; color: #606266; }
.info-row { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0; font-size: 13px; }
.info-row span { color: #909399; flex: none; }
.info-row b { font-weight: 500; text-align: right; word-break: break-word; }
.reject-note { margin-top: 10px; }
.actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 14px;
  padding-top: 12px; border-top: 1px solid #f2f6fc; }
.hint { color: #909399; font-size: 12px; }
.event { padding: 8px 0; border-bottom: 1px dashed #f0f0f0; }
.event-title { font-size: 13px; font-weight: 600; }
.event-actor { color: #409eff; font-weight: 400; margin-left: 6px; font-size: 12px; }
.event-note { font-size: 12px; color: #606266; margin-top: 2px; }
.event-time { font-size: 11px; color: #c0c4cc; margin-top: 2px; }
.empty { color: #909399; font-size: 13px; padding: 8px 0; }

@media (max-width: 1024px) {
  .grid { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .page { padding: 10px 10px 72px; }
  .shift-ops { width: 100%; }
  .shift-ops :deep(.el-select) { width: 100% !important; }
  .actions {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    margin: 0;
    padding: 10px 12px;
    background: #fff;
    border-top: 1px solid #ebeef5;
    z-index: 20;
  }
}
</style>
