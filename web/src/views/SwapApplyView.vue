<script setup lang="ts">
import type { AxiosError } from 'axios'
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { PersonOut, RosterItem } from '@/api/types'
import SwapCalendar from '@/components/SwapCalendar.vue'
import SwapResultCard from '@/components/SwapResultCard.vue'
import { useAuthStore } from '@/stores/auth'

type Step = 'mine' | 'theirs' | 'confirm' | 'done'
interface ApiErrorDetail { detail?: { code?: string } }

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const myId = computed(() => auth.user?.id ?? 0)

function parseMonth(raw: unknown): string {
  const value = typeof raw === 'string' ? raw : ''
  const m = /^(\d{4})-(\d{2})$/.exec(value)
  if (m && Number(m[2]) >= 1 && Number(m[2]) <= 12) return value
  return dayjs().format('YYYY-MM')
}
function gridRange(value: string): { from: string; to: string } {
  const first = dayjs(value + '-01')
  return {
    from: first.startOf('week').format('YYYY-MM-DD'),
    to: first.endOf('month').endOf('week').format('YYYY-MM-DD'),
  }
}

const month = ref(parseMonth(route.query.month))
const monthModel = computed({
  get: () => month.value,
  set: (v: string) => applyMonth(v),
})
const items = ref<RosterItem[]>([])
const step = ref<Step>('mine')
const mine = ref<RosterItem[]>([])
const theirs = ref<RosterItem[]>([])
const targetId = ref<number | null>(null)
const persons = ref<{ id: number; name: string }[]>([])
const loading = ref(false)
const submitting = ref(false)
const submitted = ref(false)
const submitOutcome = ref<'created' | 'duplicate'>('created')

const preselectIds = (typeof route.query.shift === 'string' ? route.query.shift : '')
  .split(',')
  .map((v) => Number(v))
  .filter((n) => Number.isInteger(n) && n > 0)
let loadSeq = 0
let preselectApplied = false

// ============== 班次可用性（与后端 _valid_shift 对齐） ==============
function isAvailable(item: RosterItem): boolean {
  if (item.leave_status) return false
  if (item.status !== 'scheduled') return false
  if (item.leave_request_id || item.coverage_id) return false
  if (item.mark !== 'none') return false
  let end = dayjs(`${item.duty_date} ${item.end_time}`)
  if (item.end_time <= item.start_time) end = end.add(1, 'day')
  return dayjs().isBefore(end)
}
function disableReason(item: RosterItem): string {
  if (item.leave_status === 'pending') return '该班次有请假待审批'
  if (item.leave_status) return '该班次已有请假'
  if (item.status === 'leave_pending') return '该班次已有请假'
  if (item.status === 'covered') return '该班次已顶班'
  if (item.status === 'conflict') return '该班次存在冲突'
  if (item.leave_request_id) return '该班次已有请假'
  if (item.coverage_id) return '该班次已顶班'
  if (item.mark === 'swap') return '该班次换班中'
  if (item.mark === 'cover') return '该班次顶班中'
  if (item.mark === 'substitute') return '该班次代班中'
  return '该班次已结束或不可换'
}

// ============== 选择与派生 ==============
function sortKey(i: RosterItem): string {
  return i.duty_date + i.start_time
}
function toggle(list: Ref<RosterItem[]>, item: RosterItem): void {
  const idx = list.value.findIndex((x) => x.id === item.id)
  if (idx >= 0) list.value.splice(idx, 1)
  else list.value.push(item)
}

const mineSorted = computed(() => [...mine.value].sort((a, b) => sortKey(a).localeCompare(sortKey(b))))
const theirsSorted = computed(() => [...theirs.value].sort((a, b) => sortKey(a).localeCompare(sortKey(b))))
const mineIds = computed(() => new Set(mine.value.map((i) => i.id)))
const theirIds = computed(() => new Set(theirs.value.map((i) => i.id)))

const availables = computed(() => items.value.filter(isAvailable))
const myAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id === myId.value).map((i) => i.id)),
)
const otherAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id !== myId.value).map((i) => i.id)),
)
const targetAvailIds = computed(
  () => new Set(availables.value.filter((i) => i.original_person_id === targetId.value).map((i) => i.id)),
)

const scopeIds = computed<Set<number> | null>(() => {
  if (step.value === 'mine') return myAvailIds.value
  if (step.value === 'theirs') {
    const s = new Set(targetId.value === null ? otherAvailIds.value : targetAvailIds.value)
    for (const id of mineIds.value) s.add(id)
    return s
  }
  const s = new Set(mineIds.value)
  for (const id of theirIds.value) s.add(id)
  return s
})

const countMatched = computed(() => mine.value.length > 0 && theirs.value.length === mine.value.length)
const remainingNeed = computed(() => Math.max(0, mine.value.length - theirs.value.length))
const exceeded = computed(() => theirs.value.length > mine.value.length)
const targetName = computed(
  () => persons.value.find((p) => p.id === targetId.value)?.name ?? theirs.value[0]?.person_name ?? '对方',
)
const activeStep = computed(() =>
  step.value === 'mine' ? 0 : step.value === 'theirs' ? 1 : step.value === 'confirm' ? 2 : 3,
)

// ============== 同日双班风险（仅已加载月份） ==============
function dupDateLabels(dates: string[], make: (label: string) => string): string[] {
  const count = new Map<string, number>()
  for (const d of dates) count.set(d, (count.get(d) ?? 0) + 1)
  return [...count.entries()]
    .filter(([, n]) => n > 1)
    .map(([d]) => make(dayjs(d).format('MM-DD')))
}
const sameDayWarnings = computed<string[]>(() => {
  if (targetId.value === null) return []
  const myKeep = items.value.filter(
    (i) => i.original_person_id === myId.value && !mineIds.value.has(i.id),
  )
  const hisKeep = items.value.filter(
    (i) => i.original_person_id === targetId.value && !theirIds.value.has(i.id),
  )
  return [
    ...dupDateLabels(
      [...myKeep.map((i) => i.duty_date), ...theirs.value.map((i) => i.duty_date)],
      (d) => `你在 ${d} 当天将有两个班次`,
    ),
    ...dupDateLabels(
      [...hisKeep.map((i) => i.duty_date), ...mine.value.map((i) => i.duty_date)],
      (d) => `${targetName.value} 在 ${d} 当天将有两个班次`,
    ),
  ]
})

// ============== 数据加载 ==============
async function loadPersons() {
  try {
    const list: PersonOut[] = await api.persons()
    const scope = new Set<number>()
    for (const i of availables.value) scope.add(i.original_person_id)
    persons.value = list
      .filter((p) => p.status === 'active' && p.id !== myId.value)
      .map((p) => ({ id: p.id, name: p.name }))
      .sort((a, b) => Number(scope.has(b.id)) - Number(scope.has(a.id)))
  } catch { /* 下拉为空不影响主流程 */ }
}

async function loadMonth() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const { from, to } = gridRange(month.value)
    const res = await api.roster(from, to)
    if (seq !== loadSeq) return
    items.value = res
    if (!preselectApplied) {
      preselectApplied = true
      for (const id of preselectIds) {
        const it = items.value.find(
          (i) => i.id === id && i.original_person_id === myId.value && isAvailable(i),
        )
        if (it && !mine.value.some((m) => m.id === it.id)) mine.value.push(it)
      }
    }
  } catch {
    /* 错误提示由 axios 拦截器统一处理 */
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function applyMonth(next: string) {
  const m = /^(\d{4})-(\d{2})$/.exec(next)
  if (!m || Number(m[2]) < 1 || Number(m[2]) > 12) return
  if (next === month.value) return
  month.value = next
  loadMonth()
}
function gotoMonth(dir: number) {
  applyMonth(dayjs(month.value + '-01').add(dir, 'month').format('YYYY-MM'))
}
function gotoToday() {
  applyMonth(dayjs().format('YYYY-MM'))
}

// ============== 展示辅助 ==============
function label(it: RosterItem): string {
  return `${dayjs(it.duty_date).format('MM-DD')} ${it.shift_name}`
}
function goBack() {
  if (window.history.length > 1) router.back()
  else router.push({ name: 'roster' })
}

// ============== 日历点选 ==============
function onCalendarSelect(item: RosterItem) {
  if (submitted.value || step.value === 'confirm') return
  if (!isAvailable(item)) {
    ElMessage.warning(disableReason(item))
    return
  }
  if (step.value === 'mine') {
    if (item.original_person_id !== myId.value) {
      ElMessage.warning('步骤①只能选择自己的班次')
      return
    }
    toggle(mine, item)
    return
  }
  if (item.original_person_id === myId.value) return
  if (targetId.value === null) {
    targetId.value = item.original_person_id
    theirs.value = [item]
    return
  }
  if (item.original_person_id !== targetId.value) {
    ElMessage.warning(`已选定 ${targetName.value}，如需换人请用上方下拉`)
    return
  }
  toggle(theirs, item)
}

// ============== 列表与对方人编辑 ==============
function removeMine(m: RosterItem) {
  mine.value = mine.value.filter((x) => x.id !== m.id)
}
function removeTheir(t: RosterItem) {
  theirs.value = theirs.value.filter((x) => x.id !== t.id)
}
function clearAll() {
  mine.value = []
  theirs.value = []
  targetId.value = null
  step.value = 'mine'
}

function goChanges() {
  router.push({ name: 'changes' })
}
function goRoster() {
  router.push({ name: 'roster' })
}
function startAgain() {
  clearAll()
  submitted.value = false
  submitOutcome.value = 'created'
}

function onTargetSelect(v: number | null | undefined) {
  onTargetChange(v ?? null)
}
function onTargetChange(val: number | null) {
  if (val === targetId.value) return
  if (theirs.value.length > 0) {
    ElMessageBox.confirm('切换对方人将清空已选的他方班次，是否继续？', '提示', { type: 'warning' })
      .then(() => {
        theirs.value = []
        targetId.value = val
      })
      .catch(() => { /* 保持不变 */ })
  } else {
    targetId.value = val
  }
}

// ============== 步骤与提交 ==============
function goStep(s: Step) {
  if (s === 'theirs' && mine.value.length === 0) {
    ElMessage.warning('请先选择至少 1 个自己的班次')
    return
  }
  if (s === 'confirm' && !countMatched.value) {
    ElMessage.warning(`请选择与你的 ${mine.value.length} 个班次数量相同的对方班次`)
    return
  }
  step.value = s
}

async function onSubmit() {
  if (submitted.value || submitting.value) return
  if (targetId.value === null || !countMatched.value) return
  const payload = mineSorted.value.map((m, i) => ({
    initiator_shift_id: m.id,
    target_shift_id: theirsSorted.value[i].id,
  }))
  submitting.value = true
  try {
    await api.createSwap(targetId.value, payload)
    submitOutcome.value = 'created'
    submitted.value = true
    step.value = 'done'
  } catch (e) {
    const err = e as AxiosError<ApiErrorDetail>
    if (err.response?.status === 409 && err.response.data?.detail?.code === 'duplicate_swap') {
      submitOutcome.value = 'duplicate'
      submitted.value = true
      step.value = 'done'
    }
    /* 其他错误由 axios 拦截器提示，保留已选内容 */
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  loadMonth().then(() => loadPersons())
})
</script>

<template>
  <div class="page" v-loading="loading">
    <!-- 顶栏 -->
    <div class="topbar">
      <div class="topbar-left">
        <el-button text @click="goBack">← 返回排班</el-button>
        <span class="title">发起换班</span>
      </div>
      <el-steps :active="activeStep" align-center finish-status="success" class="stepper">
        <el-step title="选我的班次" />
        <el-step title="选对方班次" />
        <el-step title="确认提交" />
      </el-steps>
      <div class="topbar-right">
        <el-button size="small" @click="gotoMonth(-1)">‹ 上月</el-button>
        <el-date-picker
          v-model="monthModel"
          type="month"
          value-format="YYYY-MM"
          :clearable="false"
          size="small"
          style="width: 140px"
        />
        <el-button size="small" @click="gotoMonth(1)">下月 ›</el-button>
        <el-button size="small" @click="gotoToday">回到本月</el-button>
      </div>
    </div>

    <div class="body">
      <!-- 左：操作面板 -->
      <div class="panel" :class="{ 'is-done': step === 'done' }">
        <!-- ① 选我的 -->
        <template v-if="step === 'mine'">
          <div class="hint">点日历上你自己的班次，可多选（再点一次取消）</div>
          <div class="list">
            <div v-if="mineSorted.length === 0" class="empty">尚未选择班次</div>
            <div v-for="m in mineSorted" :key="m.id" class="row">
              <span class="tag mine-tag">{{ label(m) }}</span>
              <el-button text size="small" class="x" @click="removeMine(m)">×</el-button>
            </div>
          </div>
        </template>

        <!-- ② 选他的 -->
        <template v-else-if="step === 'theirs'">
          <div class="target-row">
            <span class="target-label">对方人：</span>
            <el-select
              :model-value="targetId"
              placeholder="选择对方人"
              clearable
              size="small"
              style="width: 150px"
              @update:model-value="onTargetSelect"
            >
              <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
          </div>
          <div class="count-line" :class="{ bad: theirs.length > 0 && !countMatched }">
            他的 {{ theirs.length }} / 你的 {{ mine.length }}
          </div>
          <div class="list">
            <div class="group-title">我的（{{ mine.length }}）</div>
            <div v-if="mineSorted.length === 0" class="empty">尚未选择班次</div>
            <div v-for="m in mineSorted" :key="m.id" class="row">
              <span class="tag mine-tag">{{ label(m) }}</span>
              <el-button text size="small" class="x" @click="removeMine(m)">×</el-button>
            </div>

            <div class="group-title">他的（{{ theirs.length }}）</div>
            <div v-if="theirsSorted.length === 0" class="empty">点日历上他的班次</div>
            <div v-for="t in theirsSorted" :key="t.id" class="row">
              <span class="tag theirs-tag">{{ t.person_name }}·{{ label(t) }}</span>
              <el-button text size="small" class="x" @click="removeTheir(t)">×</el-button>
            </div>
          </div>
          <div v-if="remainingNeed > 0" class="need">还需再选 {{ remainingNeed }} 个</div>
          <div v-else-if="exceeded" class="need bad">
            已超过你的 {{ mine.length }} 个，请取消多余的
          </div>
        </template>

        <!-- ③ 确认 -->
        <template v-else-if="step === 'confirm'">
          <SwapResultCard
            :mine="mineSorted"
            :theirs="theirsSorted"
            :target-name="targetName"
            :warnings="sameDayWarnings"
            :items="items"
            :my-id="myId"
          />
        </template>

        <!-- ④ 已提交成功态 -->
        <template v-else>
          <div class="done-card">
            <div class="done-head">
              <span class="done-check">✓</span>
              <span class="done-title">{{ submitOutcome === 'created' ? '换班申请已提交' : '该换班申请已存在' }}</span>
            </div>
            <div class="done-sub">
              <template v-if="submitOutcome === 'created'">等待 <b>{{ targetName }}</b> 确认，结果会同步到变更中心。</template>
              <template v-else>相同申请此前已提交，可到变更中心查看进度。</template>
            </div>
            <div class="done-status"><span class="dotp"></span>当前状态：待对方确认</div>
            <div class="done-detail">
              <div class="dt">我交出（{{ mineSorted.length }} 班）</div>
              <div><span v-for="m in mineSorted" :key="m.id" class="pill mine">{{ label(m) }}</span></div>
              <div class="dt">我接手（{{ theirsSorted.length }} 班）</div>
              <div><span v-for="t in theirsSorted" :key="t.id" class="pill theirs">{{ label(t) }}</span></div>
            </div>
            <div class="done-acts">
              <el-button type="primary" @click="goChanges">去变更中心查看 / 跟踪</el-button>
              <el-button @click="goRoster">返回排班</el-button>
              <el-button text @click="startAgain">再发起一个换班</el-button>
            </div>
          </div>
        </template>

        <div class="panel-foot" v-if="step !== 'done'">
          <span class="count">
            <template v-if="step === 'mine'">已选 {{ mine.length }} 个</template>
            <template v-else-if="step === 'theirs'">已选 {{ theirs.length }} / {{ mine.length }}</template>
            <template v-else>互换 {{ mine.length }} 个班次</template>
          </span>
          <div class="foot-actions">
            <el-button v-if="mine.length > 0 && step === 'mine'" text size="small" @click="clearAll">清空</el-button>
            <template v-if="step === 'mine'">
              <el-button type="primary" size="small" :disabled="mine.length === 0" @click="goStep('theirs')">
                下一步 →
              </el-button>
            </template>
            <template v-else-if="step === 'theirs'">
              <el-button size="small" @click="goStep('mine')">上一步</el-button>
              <el-button type="primary" size="small" :disabled="!countMatched" @click="goStep('confirm')">
                下一步 →
              </el-button>
            </template>
            <template v-else>
              <el-button size="small" @click="goStep('theirs')">上一步</el-button>
              <el-button type="primary" size="small" :loading="submitting" :disabled="submitted" @click="onSubmit">
                {{ submitted ? '已提交' : '提交换班' }}
              </el-button>
            </template>
          </div>
        </div>
      </div>

      <!-- 右：日历 -->
      <div class="cal-wrap">
        <div v-if="step === 'mine' && !loading && myAvailIds.size === 0" class="cal-empty">
          本月你没有可换的班次，试试切换月份或查看下月
        </div>
        <SwapCalendar
          v-else
          :month="month"
          :items="items"
          :my-id="myId"
          :mine-ids="mineIds"
          :their-ids="theirIds"
          :scope-ids="scopeIds"
          :readonly="step === 'done'"
          @select="onCalendarSelect"
        />
        <div class="legend">
          <span><i class="dot mine-dot"></i>我的（已选）</span>
          <span><i class="dot theirs-dot"></i>他的（已选）</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  height: 100%;
  box-sizing: border-box;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.topbar {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.topbar-left { display: flex; align-items: center; gap: 8px; }
.title { font-size: 15px; font-weight: 700; color: #303133; }
.stepper { flex: 1; max-width: 420px; min-width: 240px; }
.topbar-right { display: flex; align-items: center; gap: 4px; }
.body { flex: 1; min-height: 0; display: flex; gap: 10px; align-items: stretch; }
.panel {
  flex: 0 0 280px;
  min-height: 0;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.hint {
  flex: none;
  font-size: 12px;
  color: #606266;
  background: #ecf5ff;
  border: 1px solid #d9ecff;
  border-radius: 4px;
  padding: 6px 8px;
}
.target-row { flex: none; display: flex; align-items: center; gap: 4px; font-size: 13px; }
.target-label { color: #606266; flex: none; }
.count-line { flex: none; font-size: 12px; color: #606266; }
.count-line.bad { color: #f56c6c; font-weight: 600; }
.list { display: flex; flex-direction: column; gap: 4px; overflow-y: auto; flex: 1; min-height: 0; }
.group-title { font-size: 11px; color: #909399; margin-top: 4px; }
.empty { font-size: 12px; color: #c0c4cc; text-align: center; padding: 10px 0; }
.row { display: flex; align-items: center; gap: 4px; }
.tag {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  line-height: 18px;
  padding: 1px 6px;
  border-radius: 3px;
  border: 1px solid #e4e7ed;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mine-tag { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.theirs-tag { background: #dcfce7; border-color: #86efac; color: #166534; }
.x { color: #f56c6c; padding: 0 2px; flex: none; }
.need { flex: none; font-size: 11px; color: #e6a23c; }
.need.bad { color: #f56c6c; }
.panel-foot {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  border-top: 1px solid #ebeef5;
  padding-top: 7px;
}
.count { font-size: 12px; color: #606266; }
.foot-actions { display: flex; align-items: center; gap: 6px; }
.cal-wrap { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
.cal-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  color: #909399;
  background: #fff;
  border: 1px dashed #e4e7ed;
  border-radius: 8px;
}
.legend { flex: none; display: flex; gap: 14px; font-size: 11px; color: #606266; flex-wrap: wrap; }
.legend .dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  vertical-align: middle;
  margin-right: 4px;
}
.mine-dot { background: #dbeafe; border: 1px solid #93c5fd; }
.theirs-dot { background: #dcfce7; border: 1px solid #86efac; }
.panel.is-done { background: #f0f9eb; border-color: #e1f3d8; }
.done-card { display: flex; flex-direction: column; gap: 10px; height: 100%; }
.done-head { display: flex; align-items: center; gap: 8px; }
.done-check { width: 24px; height: 24px; border-radius: 50%; background: #67c23a; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 15px; flex: none; }
.done-title { font-size: 15px; font-weight: 700; color: #529b2e; }
.done-sub { font-size: 12px; color: #606266; line-height: 1.6; }
.done-sub b { color: #303133; }
.done-status { font-size: 12px; color: #e6a23c; display: flex; align-items: center; gap: 6px; }
.done-status .dotp { width: 7px; height: 7px; border-radius: 50%; background: #e6a23c; }
.done-detail { background: #fff; border: 1px solid #ebeef5; border-radius: 6px; padding: 10px; font-size: 12px; overflow-y: auto; flex: 1; min-height: 0; }
.done-detail .dt { color: #909399; font-size: 11px; margin: 8px 0 4px; }
.done-detail .dt:first-child { margin-top: 0; }
.pill { display: inline-block; border-radius: 3px; padding: 1px 6px; margin: 0 4px 4px 0; font-size: 12px; line-height: 18px; border: 1px solid; }
.pill.mine { background: #dbeafe; border-color: #93c5fd; color: #1e40af; }
.pill.theirs { background: #dcfce7; border-color: #86efac; color: #166534; }
.done-acts { display: flex; flex-direction: column; gap: 8px; flex: none; }
.done-acts .el-button { margin: 0; width: 100%; }
@media (max-width: 1024px) {
  .page { height: auto; padding: 8px 10px 12px; }
  .body { flex-direction: column; }
  .panel { flex: none; width: 100%; }
  .list { max-height: 180px; flex: none; }
  .stepper { order: 3; flex: 1 0 100%; max-width: none; margin-top: 4px; }
}
</style>
