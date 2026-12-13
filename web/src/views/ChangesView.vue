<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { CoverageOut, RosterItem, SubstituteOut, SwapOut, SwapShiftBrief } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const swaps = ref<SwapOut[]>([])
const substitutes = ref<SubstituteOut[]>([])
const coverages = ref<CoverageOut[]>([])
const allShifts = ref<RosterItem[]>([])
const myShifts = ref<RosterItem[]>([])
const form = ref<{ substitute_id: number | null; duty_shift_id: number | null }>({ substitute_id: null, duty_shift_id: null })
const tab = ref('pending')
const busy = ref(false)

const myId = computed(() => auth.user?.id ?? 0)

const pendingSwaps = computed(() => swaps.value.filter((s) => s.status === 'pending' && s.target_id === myId.value))
const otherSwaps = computed(() => swaps.value.filter((s) => s.target_id !== myId.value))
const pendingSubs = computed(() => substitutes.value.filter((s) => s.status === 'pending' && s.substitute_id === myId.value))
const otherSubs = computed(() => substitutes.value.filter((s) => s.substitute_id !== myId.value))
const pendingCovs = computed(() => coverages.value.filter((c) => c.status === 'pending' && c.assignee_id === myId.value))

function shiftLabel(id: number): string {
  const r = allShifts.value.find((x) => x.id === id)
  return r ? `${r.duty_date} ${r.shift_name}` : '未知班次'
}

function briefLabel(b: SwapShiftBrief): string {
  return `${dayjs(b.duty_date).format('MM-DD')} ${b.shift_name}`
}
function hasSwapDetail(s: SwapOut): boolean {
  return (s.initiator_shifts?.length ?? 0) > 0 || (s.target_shifts?.length ?? 0) > 0
}
function initiatorName(s: SwapOut): string {
  return s.initiator_shifts?.[0]?.person_name || '对方'
}
function targetName(s: SwapOut): string {
  return s.target_shifts?.[0]?.person_name || '对方'
}

type TagType = 'success' | 'info' | 'warning' | 'danger'
const SWAP_STATUS: Record<string, { text: string; type: TagType }> = {
  pending: { text: '待对方确认', type: 'warning' },
  effective: { text: '已生效', type: 'success' },
  rejected: { text: '已拒绝', type: 'danger' },
  director_rejected: { text: '已驳回', type: 'danger' },
  cancelled: { text: '已取消', type: 'info' },
}
function swapStatus(s: SwapOut): { text: string; type: TagType } {
  return SWAP_STATUS[s.status] ?? { text: '未知状态', type: 'info' }
}

const TZ = '+08:00'

async function load(): Promise<void> {
  swaps.value = await api.swaps()
  substitutes.value = await api.substitutes()
  coverages.value = await api.myCoverages()
  const now = dayjs(dayjs().format('YYYY-MM-DDTHH:mm:ss') + TZ)
  const from = now.format('YYYY-MM-DD')
  const to = now.add(60, 'day').format('YYYY-MM-DD')
  const all = await api.roster(from, to)
  allShifts.value = all
  myShifts.value = all.filter((r) => {
    if (r.actual_person_id !== myId.value) return false
    if (r.status !== 'scheduled' || r.mark !== 'none') return false
    let end = dayjs(r.duty_date + 'T' + r.end_time + TZ)
    if (r.end_time <= r.start_time) {
      end = end.add(1, 'day')
    }
    if (end.isValid() && now.isAfter(end)) return false
    return true
  })
}

async function confirmSwap(id: number): Promise<void> {
  await api.confirmSwap(id)
  ElMessage.success('换班已生效')
  await load()
}

async function rejectSwap(id: number): Promise<void> {
  await api.rejectSwap(id)
  ElMessage.success('已拒绝')
  await load()
}

async function cancelSwap(id: number): Promise<void> {
  await api.cancelSwap(id)
  ElMessage.success('已取消')
  await load()
}

async function directorReject(id: number): Promise<void> {
  await api.directorRejectSwap(id)
  ElMessage.success('已驳回')
  await load()
}

async function confirmSub(id: number): Promise<void> {
  await api.confirmSubstitute(id)
  ElMessage.success('代班已生效')
  await load()
}

async function rejectSub(id: number): Promise<void> {
  await api.rejectSubstitute(id)
  ElMessage.success('已拒绝')
  await load()
}

async function confirmCov(id: number): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    await api.confirmCoverage(id)
    ElMessage.success('顶班已确认')
    await load()
  } finally {
    busy.value = false
  }
}

async function rejectCov(id: number): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    await api.rejectCoverage(id)
    ElMessage.success('已拒绝顶班')
    await load()
  } finally {
    busy.value = false
  }
}

async function createSub(): Promise<void> {
  if (busy.value) return
  if (!form.value.substitute_id || !form.value.duty_shift_id) {
    ElMessage.warning('请选择代班人与班次')
    return
  }
  if (form.value.substitute_id === myId.value) {
    ElMessage.warning('不可代班自己')
    return
  }
  busy.value = true
  try {
    await api.createSubstitute(form.value.substitute_id, form.value.duty_shift_id)
    ElMessage.success('代班申请已发送')
    form.value = { substitute_id: null, duty_shift_id: null }
    await load()
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <el-tabs v-model="tab">
      <el-tab-pane label="待我确认" name="pending">
        <el-card v-if="pendingCovs.length" header="顶班待确认">
          <div v-for="c in pendingCovs" :key="c.id" class="row">
            <span>{{ shiftLabel(c.duty_shift_id) }} · 顶班</span>
            <div>
              <el-button size="small" type="primary" :loading="busy" @click="confirmCov(c.id)">确认</el-button>
              <el-button size="small" :disabled="busy" @click="rejectCov(c.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
        <el-card v-if="pendingSwaps.length" header="换班待确认">
          <div v-for="s in pendingSwaps" :key="s.id" class="row swap-row">
            <div v-if="hasSwapDetail(s)" class="swap-info">
              <div class="swap-title">{{ initiatorName(s) }} 申请与你互换班次</div>
              <div class="swap-line">
                <span class="k">你将接手</span>
                <span v-for="b in s.initiator_shifts" :key="'in-' + b.id" class="pill incoming">{{ briefLabel(b) }}</span>
              </div>
              <div class="swap-line">
                <span class="k">你将交出</span>
                <span v-for="b in s.target_shifts" :key="'out-' + b.id" class="pill outgoing">{{ briefLabel(b) }}</span>
              </div>
            </div>
            <div v-else class="swap-info">
              <div class="swap-title">你收到一条换班申请</div>
            </div>
            <div class="swap-actions">
              <el-button size="small" type="primary" @click="confirmSwap(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSwap(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
        <el-card v-if="pendingSubs.length" header="代班待确认" style="margin-top: 12px">
          <div v-for="s in pendingSubs" :key="s.id" class="row">
            <span>{{ shiftLabel(s.duty_shift_id) }} · 代班</span>
            <div>
              <el-button size="small" type="primary" :loading="busy" @click="confirmSub(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSub(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
        <el-empty v-if="!pendingSwaps.length && !pendingSubs.length && !pendingCovs.length" description="暂无待确认事项" />
      </el-tab-pane>

      <el-tab-pane label="我的申请" name="mine">
        <el-card header="我发起的换班">
          <div v-for="s in otherSwaps" :key="s.id" class="row swap-row">
            <div v-if="hasSwapDetail(s)" class="swap-info">
              <div class="swap-title">
                与 {{ targetName(s) }} 的换班
                <el-tag size="small" :type="swapStatus(s).type" class="status-tag">{{ swapStatus(s).text }}</el-tag>
              </div>
              <div class="swap-line">
                <span class="k">我交出</span>
                <span v-for="b in s.initiator_shifts" :key="'out-' + b.id" class="pill outgoing">{{ briefLabel(b) }}</span>
              </div>
              <div class="swap-line">
                <span class="k">我接手</span>
                <span v-for="b in s.target_shifts" :key="'in-' + b.id" class="pill incoming">{{ briefLabel(b) }}</span>
              </div>
            </div>
            <div v-else class="swap-info">
              <div class="swap-title">
                与 {{ targetName(s) }} 的换班申请
                <el-tag size="small" :type="swapStatus(s).type" class="status-tag">{{ swapStatus(s).text }}</el-tag>
              </div>
            </div>
            <div class="swap-actions">
              <el-button v-if="s.status === 'pending' || s.initiator_id === myId" size="small" @click="cancelSwap(s.id)">取消</el-button>
              <el-button v-if="auth.isDirector && s.status === 'pending'" size="small" type="danger" @click="directorReject(s.id)">驳回</el-button>
            </div>
          </div>
          <el-empty v-if="!otherSwaps.length" description="暂无换班申请" />
        </el-card>
        <el-card header="发起代班" style="margin-top: 12px">
          <el-form inline>
            <el-form-item label="我的班次">
              <el-select v-model="form.duty_shift_id" placeholder="选择班次" style="width: 220px">
                <el-option v-for="s in myShifts" :key="s.id" :value="s.id"
                           :label="`${s.duty_date} ${s.shift_name}`" />
              </el-select>
            </el-form-item>
            <el-form-item label="代班人ID">
              <el-input-number v-model="form.substitute_id" :min="1" :step="1"
                               :disabled="busy || form.substitute_id === myId" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="busy" @click="createSub">提交</el-button>
            </el-form-item>
          </el-form>
          <div class="hint">可从「值班日志 / 排班日历」确认同事工号后填写人员 ID。</div>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.row { display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.hint { color: #909399; font-size: 12px; }
.swap-row { align-items: flex-start; flex-wrap: wrap; gap: 8px; }
.swap-info { flex: 1; min-width: 200px; }
.swap-title { font-size: 13px; font-weight: 600; color: #303133; }
.swap-line { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; margin-top: 4px; font-size: 12px; }
.swap-line .k { color: #909399; flex: none; }
.pill { padding: 0 6px; border-radius: 3px; font-size: 11px; line-height: 18px; border: 1px solid #e4e7ed; }
.pill.incoming { background: #dcfce7; border-color: #86efac; color: #166534; }
.pill.outgoing { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.swap-actions { flex: none; margin-left: auto; }
.status-tag { margin-left: 8px; vertical-align: middle; }
</style>
