<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { CoverageOut, PersonOut, RosterItem, SubstituteOut, SwapOut, SwapShiftBrief } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const swaps = ref<SwapOut[]>([])
const substitutes = ref<SubstituteOut[]>([])
const coverages = ref<CoverageOut[]>([])
const allShifts = ref<RosterItem[]>([])
const persons = ref<PersonOut[]>([])
const tab = ref('pending')
const busy = ref(false)

const myId = computed(() => auth.user?.id ?? 0)

const pendingSwaps = computed(() => swaps.value.filter((s) => s.status === 'pending' && s.target_id === myId.value))
/** 我参与过的换班（待我确认的已在上方单独展示，避免重复） */
const otherSwaps = computed(() =>
  swaps.value.filter((s) => !(s.status === 'pending' && s.target_id === myId.value)),
)
const pendingSubs = computed(() => substitutes.value.filter((s) => s.status === 'pending' && s.substitute_id === myId.value))
const mySubs = computed(() => substitutes.value.filter((s) => s.requester_id === myId.value))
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
function isTarget(s: SwapOut): boolean {
  return s.target_id === myId.value
}
/** 对方姓名：以「我」的视角取另一方，旁观者（主任）沿用接手方 */
function counterpartName(s: SwapOut): string {
  return isTarget(s) ? initiatorName(s) : targetName(s)
}
/** 以「我」为视角：我交出 / 我接手 */
function myOutShifts(s: SwapOut): SwapShiftBrief[] {
  return (isTarget(s) ? s.target_shifts : s.initiator_shifts) ?? []
}
function myInShifts(s: SwapOut): SwapShiftBrief[] {
  return (isTarget(s) ? s.initiator_shifts : s.target_shifts) ?? []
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

const SUB_STATUS: Record<string, { text: string; type: TagType }> = {
  pending: { text: '待确认', type: 'warning' },
  effective: { text: '已生效', type: 'success' },
  rejected: { text: '已拒绝', type: 'danger' },
  cancelled: { text: '已取消', type: 'info' },
}
function subStatus(s: SubstituteOut): { text: string; type: TagType } {
  return SUB_STATUS[s.status] ?? { text: '未知状态', type: 'info' }
}
function personName(id: number): string {
  return persons.value.find((p) => p.id === id)?.name ?? '该同事'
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
  persons.value = await api.persons()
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

async function cancelSub(id: number): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    await api.cancelSubstitute(id)
    ElMessage.success('已取消')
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
            <span>
              {{ c.duty_date }} {{ c.shift_name }} {{ c.start_time }}-{{ c.end_time }}
              · 替 {{ c.leave_person_name }}（{{ c.leave_type }}）
            </span>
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
        <el-card header="我的换班">
          <div v-for="s in otherSwaps" :key="s.id" class="row swap-row">
            <div v-if="hasSwapDetail(s)" class="swap-info">
              <div class="swap-title">
                与 {{ counterpartName(s) }} 的换班
                <el-tag size="small" :type="swapStatus(s).type" class="status-tag">{{ swapStatus(s).text }}</el-tag>
              </div>
              <div class="swap-line">
                <span class="k">我交出</span>
                <span v-for="b in myOutShifts(s)" :key="'out-' + b.id" class="pill outgoing">{{ briefLabel(b) }}</span>
              </div>
              <div class="swap-line">
                <span class="k">我接手</span>
                <span v-for="b in myInShifts(s)" :key="'in-' + b.id" class="pill incoming">{{ briefLabel(b) }}</span>
              </div>
            </div>
            <div v-else class="swap-info">
              <div class="swap-title">
                与 {{ counterpartName(s) }} 的换班申请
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
        <el-card header="我发起的代班" style="margin-top: 12px">
          <div v-for="s in mySubs" :key="s.id" class="row">
            <span>
              {{ shiftLabel(s.duty_shift_id) }} · 代班人 {{ personName(s.substitute_id) }}
              <el-tag size="small" :type="subStatus(s).type" class="status-tag">{{ subStatus(s).text }}</el-tag>
            </span>
            <el-button v-if="s.status === 'pending' || s.status === 'effective'" size="small"
                       :loading="busy" @click="cancelSub(s.id)">
              {{ s.status === 'effective' ? '撤销代班' : '取消' }}
            </el-button>
          </div>
          <el-empty v-if="!mySubs.length" description="暂无代班申请" />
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
