<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'
import type {
  PersonOut, ShiftOut, TemplateOut, TemplateVersionOut, TemplateVersionSummary,
} from '@/api/types'

/** UI 内部结构：每个班次一行，每组是一个人员数组 */
type Group = number[]
type ShiftRow = { shift_def_id: number; groups: Group[]; startIndex: number }
type PreviewCell = { names: string[]; ids: number[] }
type PreviewDay = { date: string; weekday: string; cells: PreviewCell[] }

const PREVIEW_DAYS = 12
const DAYS_OPTIONS = [30, 90, 180, 365]

const auth = useAuthStore()

const template = ref<TemplateOut | null>(null)
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])
const rooms = ref<{ id: number; name: string }[]>([])
const currentDetail = ref<TemplateVersionOut | null>(null)

// 编辑态
const editMode = ref(false)
/** 编辑中的草稿版本；未配置首次编辑时为空 */
const editing = ref<TemplateVersionOut | null>(null)
/** 草稿是否为本次进入编辑时自动创建（取消时需清理） */
const draftCreatedOnEnter = ref(false)
const effectiveFrom = ref(dayjs().format('YYYY-MM-DD'))
const changeNote = ref('')
const rows = ref<ShiftRow[]>([])

// 发布确认
const publishDialog = ref(false)
const firstCreate = ref(false)
const publishTargetId = ref<number | null>(null)
const publishTargetNumber = ref(0)
const publishDays = ref(90)
const publishPreview = ref<{
  actual_start: string; end_date: string; skipped_past_days: number;
  coverage_count: number; conflict_count: number; conflict_days: number;
  preset_effective_from: string
} | null>(null)
const publishLoading = ref(false)

// 版本历史抽屉 + 只读查看
const historyOpen = ref(false)
const viewVersion = ref<TemplateVersionOut | null>(null)
const viewOpen = ref(false)

const shiftMap = computed<Record<number, ShiftOut>>(() =>
  Object.fromEntries(shifts.value.map((s) => [s.id, s])),
)
/** 新建模板时可选班次；已停用班次只用于历史模板展示与校验 */
const activeShifts = computed<ShiftOut[]>(() => shifts.value.filter((s) => s.status === 'active'))
const personMap = computed<Record<number, string>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p.name])),
)
const personObjMap = computed<Record<number, PersonOut>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p])),
)
const roomName = computed(() => {
  const id = auth.user?.roomId ?? template.value?.room_id ?? null
  return rooms.value.find((r) => r.id === id)?.name ?? rooms.value[0]?.name ?? ''
})
const currentVersion = computed<TemplateVersionSummary | null>(() => template.value?.current_version ?? null)
const draftVersion = computed<TemplateVersionSummary | null>(() => template.value?.draft_version ?? null)
const versionsDesc = computed<TemplateVersionSummary[]>(() =>
  [...(template.value?.versions ?? [])].sort((a, b) => b.version_number - a.version_number),
)

/** 只读态展示当前已发布版本，编辑态展示编辑中的行 */
const displayRows = computed<ShiftRow[]>(() => {
  if (editMode.value) return rows.value
  return currentDetail.value ? versionToRows(currentDetail.value) : []
})

const previewStart = computed(() =>
  editMode.value ? effectiveFrom.value : (currentDetail.value?.effective_from ?? ''),
)

const cycleDays = computed<number>(() => {
  const gcd = (a: number, b: number): number => (b === 0 ? a : gcd(b, a % b))
  const lcm = (a: number, b: number): number => (a * b) / gcd(a, b)
  const list = displayRows.value
  if (!list.length) return 0
  const lens = list.map((r) => Math.max(1, r.groups.length))
  let acc = lens[0]
  for (const l of lens.slice(1)) acc = lcm(acc, l)
  return acc
})

const orderedRows = computed<ShiftRow[]>(() => sortRows(displayRows.value))
const previewRows = computed<PreviewDay[]>(() => buildPreview(orderedRows.value, previewStart.value))

const orderedViewRows = computed<ShiftRow[]>(() =>
  viewVersion.value ? sortRows(versionToRows(viewVersion.value)) : [],
)
const viewPreviewRows = computed<PreviewDay[]>(() =>
  viewVersion.value ? buildPreview(orderedViewRows.value, viewVersion.value.effective_from) : [],
)

const pageColorMap = computed(() => buildColorMap(displayRows.value))
const viewColorMap = computed(() => buildColorMap(orderedViewRows.value))

const weekCN = ['日', '一', '二', '三', '四', '五', '六']

function sortRows(list: ShiftRow[]): ShiftRow[] {
  return [...list].sort((a, b) => {
    const sa = shiftMap.value[a.shift_def_id]
    const sb = shiftMap.value[b.shift_def_id]
    if (!sa || !sb) return 0
    return sa.start_time < sb.start_time ? -1 : 1
  })
}

function buildPreview(source: ShiftRow[], startStr: string, days = PREVIEW_DAYS): PreviewDay[] {
  if (!source.length || !startStr) return []
  const start = dayjs(startStr)
  const out: PreviewDay[] = []
  for (let d = 0; d < days; d++) {
    const date = start.add(d, 'day')
    const cells: PreviewCell[] = source.map((r) => {
      const len = r.groups.length
      if (!len) return { names: [], ids: [] }
      const idx = ((r.startIndex ?? 0) + d) % len
      const grp = r.groups[idx] ?? []
      return { names: grp.map((pid) => personName(pid)), ids: [...grp] }
    })
    out.push({ date: date.format('YYYY-MM-DD'), weekday: weekCN[date.day()], cells })
  }
  return out
}

function fmtTime(s?: ShiftOut): string {
  if (!s) return ''
  return `${s.start_time.slice(0, 5)}-${s.end_time <= s.start_time ? '次日' : ''}${s.end_time.slice(0, 5)}`
}

function fmtDateTime(v: string | null | undefined): string {
  return v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'
}

function versionToRows(v: TemplateVersionOut): ShiftRow[] {
  return v.shifts.map((s) => ({
    shift_def_id: s.shift_def_id,
    groups: s.sequence.map((g) => [...g.persons]),
    startIndex: 0,
  }))
}

function emptyRows(): ShiftRow[] {
  return activeShifts.value.map((s) => ({
    shift_def_id: s.id,
    groups: [[]],
    startIndex: 0,
  }))
}

function personName(pid: number): string {
  if (!pid) return '未选'
  return personMap.value[pid] ?? `#${pid}`
}

/** 只读组卡用：已停用人员追加标记，预览仍显示纯姓名 */
function groupNamesMarked(group: Group): string[] {
  return group.map((pid) => {
    const p = personObjMap.value[pid]
    return p && p.status !== 'active' ? `${p.name}（停用）` : personName(pid)
  })
}

/** 班组颜色：按组内人员组合（排序后的 id 集合）分配，同组合同色，与顺序无关 */
const COMBO_COLORS = ['#409eff', '#67c23a', '#e6a23c', '#9254de', '#13c2c2', '#eb2f96', '#5c6bc0', '#a0d911']

function comboKey(group: Group): string {
  return group.filter((p) => p > 0).slice().sort((a, b) => a - b).join('-')
}

function buildColorMap(source: ShiftRow[]): Record<string, string> {
  const map: Record<string, string> = {}
  let i = 0
  for (const r of source) {
    for (const g of r.groups) {
      const key = comboKey(g)
      if (!key || key in map) continue
      map[key] = COMBO_COLORS[i % COMBO_COLORS.length]
      i += 1
    }
  }
  return map
}

function comboColor(map: Record<string, string>, group: Group): string {
  return map[comboKey(group)] ?? ''
}

function comboStyle(map: Record<string, string>, group: Group) {
  return { '--g': comboColor(map, group) || '#dcdfe6' }
}

function comboCellStyle(map: Record<string, string>, ids: number[]) {
  const c = comboColor(map, ids)
  return c ? { background: `${c}1f` } : {}
}

function allFilled(): string | null {
  for (const r of rows.value) {
    const sh = shiftMap.value[r.shift_def_id]
    if (!sh) return '存在已删除的班次，请重新配置模板'
    if (sh.status !== 'active') {
      return `班次「${sh.name}」已停用，请先在「班次配置」中启用后再保存`
    }
    const need = sh.required_count
    for (const g of r.groups) {
      const valid = g.filter((p) => p > 0)
      if (valid.length !== need) {
        return `班次「${sh.name}」有班组未选满 ${need} 人`
      }
    }
  }
  return null
}

async function load(): Promise<void> {
  const [sh, ps, rms] = await Promise.all([api.shifts(), api.persons(), api.rooms()])
  shifts.value = [...sh].sort((a, b) => (a.start_time < b.start_time ? -1 : 1))
  persons.value = ps.filter((p) => p.role !== 'admin')
  rooms.value = rms
  const tpl = await api.template()
  template.value = tpl
  if (!tpl) {
    currentDetail.value = null
    return
  }
  const showId = tpl.current_version_id
  currentDetail.value = showId ? await api.getVersion(tpl.id, showId) : null
}

function rotate<T>(arr: T[], k: number): T[] {
  if (!arr.length) return arr
  const n = ((k % arr.length) + arr.length) % arr.length
  return n === 0 ? arr : [...arr.slice(n), ...arr.slice(0, n)]
}

function rowsPayload() {
  return rows.value.map((r) => ({
    shift_def_id: r.shift_def_id,
    sequence: rotate(r.groups, r.startIndex ?? 0).map((g) => ({ persons: g })),
  }))
}

/** 编辑模板：有草稿载入草稿；否则复制当前版本建草稿；未配置则本地初始化 */
async function openEditor(): Promise<void> {
  if (editMode.value) return
  if (!template.value) {
    editing.value = null
    draftCreatedOnEnter.value = false
    effectiveFrom.value = dayjs().format('YYYY-MM-DD')
    changeNote.value = ''
    rows.value = emptyRows()
    editMode.value = true
    return
  }
  if (template.value.draft_version) {
    await loadDraft(template.value.draft_version.id)
    draftCreatedOnEnter.value = false
    editMode.value = true
    return
  }
  const base = currentDetail.value
  const payload = base
    ? {
        effective_from: base.effective_from,
        shifts: base.shifts.map((s) => ({
          shift_def_id: s.shift_def_id,
          sequence: s.sequence.map((g) => ({ persons: [...g.persons] })),
        })),
      }
    : {
        effective_from: dayjs().format('YYYY-MM-DD'),
        shifts: emptyRows().map((r) => ({
          shift_def_id: r.shift_def_id,
          sequence: r.groups.map((g) => ({ persons: [...g] })),
        })),
      }
  const created = await api.createVersion(template.value.id, payload)
  await loadDraft(created.id)
  draftCreatedOnEnter.value = true
  editMode.value = true
}

async function loadDraft(versionId: number): Promise<void> {
  if (!template.value) return
  const v = await api.getVersion(template.value.id, versionId)
  editing.value = v
  effectiveFrom.value = v.effective_from
  changeNote.value = v.change_note ?? ''
  rows.value = versionToRows(v)
}

async function patchDraft(): Promise<void> {
  if (!template.value || !editing.value) return
  await api.patchVersion(template.value.id, editing.value.id, {
    effective_from: effectiveFrom.value,
    shifts: rowsPayload(),
    change_note: changeNote.value || null,
  })
}

function addGroup(row: ShiftRow): void {
  row.groups.push([])
}

function removeGroup(row: ShiftRow, idx: number): void {
  row.groups.splice(idx, 1)
  if (idx < row.startIndex) row.startIndex -= 1
  if (row.groups.length === 0) row.groups.push([])
  if (row.startIndex >= row.groups.length) row.startIndex = 0
}

function setStart(row: ShiftRow, idx: number): void {
  row.startIndex = idx
}

async function saveDraft(): Promise<void> {
  if (!editMode.value) return
  if (!template.value || !editing.value) {
    ElMessage.warning('首次配置请点击「发布并应用」完成创建')
    return
  }
  const missing = allFilled()
  if (missing) { ElMessage.warning(missing); return }
  await patchDraft()
  ElMessage.success('草稿已保存')
  draftCreatedOnEnter.value = false
  editMode.value = false
  editing.value = null
  await load()
}

async function cancelEdit(): Promise<void> {
  if (draftCreatedOnEnter.value && template.value && editing.value) {
    await api.deleteVersion(template.value.id, editing.value.id)
    await load()
  }
  editMode.value = false
  editing.value = null
  draftCreatedOnEnter.value = false
  rows.value = []
}

async function openPublish(): Promise<void> {
  if (!editMode.value && !draftVersion.value) return
  firstCreate.value = !template.value
  publishPreview.value = null
  publishDays.value = 90
  if (firstCreate.value) {
    const missing = allFilled()
    if (missing) { ElMessage.warning(missing); return }
    publishDialog.value = true
    return
  }
  if (editMode.value) {
    const missing = allFilled()
    if (missing) { ElMessage.warning(missing); return }
    await patchDraft()
    publishTargetId.value = editing.value?.id ?? null
    publishTargetNumber.value = editing.value?.version_number ?? 0
    await load()
  } else {
    publishTargetId.value = draftVersion.value?.id ?? null
    publishTargetNumber.value = draftVersion.value?.version_number ?? 0
  }
  if (!publishTargetId.value) return
  publishDialog.value = true
  await refreshPublishPreview()
}

async function refreshPublishPreview(): Promise<void> {
  if (!template.value || !publishTargetId.value) return
  publishPreview.value = await api.previewVersion(template.value.id, publishTargetId.value, publishDays.value)
}

async function confirmPublish(): Promise<void> {
  publishLoading.value = true
  try {
    if (firstCreate.value) {
      await api.createTemplate({
        name: `${roomName.value || '机房'}排班模板`,
        description: null,
        effective_from: effectiveFrom.value,
        shifts: rowsPayload(),
      })
      ElMessage.success('模板已创建并生成 90 天排班')
      publishDialog.value = false
      editMode.value = false
      editing.value = null
      await load()
      return
    }
    if (!template.value || !publishTargetId.value) return
    const res = await api.publishVersion(template.value.id, publishTargetId.value, publishDays.value)
    const note = res.actual_start !== effectiveFrom.value ? `（实际从 ${res.actual_start} 开始）` : ''
    if (res.conflict_count > 0) {
      ElMessage.warning(`已发布 v${res.version_number}：${res.conflict_count} 个班次冲突被跳过${note}`)
    } else {
      ElMessage.success(`已发布 v${res.version_number} 并重排 ${res.days} 天排班${note}`)
    }
    publishDialog.value = false
    editMode.value = false
    editing.value = null
    draftCreatedOnEnter.value = false
    await load()
  } finally {
    publishLoading.value = false
  }
}

async function openView(v: TemplateVersionSummary): Promise<void> {
  if (!template.value) return
  viewVersion.value = await api.getVersion(template.value.id, v.id)
  viewOpen.value = true
}

async function editDraftFromHistory(v: TemplateVersionSummary): Promise<void> {
  await loadDraft(v.id)
  draftCreatedOnEnter.value = false
  editMode.value = true
  historyOpen.value = false
}

async function deleteDraftVersion(v: TemplateVersionSummary): Promise<void> {
  if (!template.value) return
  try {
    await ElMessageBox.confirm(`确定删除草稿 v${v.version_number} 吗？`, '删除草稿', { type: 'warning' })
  } catch { return }
  await api.deleteVersion(template.value.id, v.id)
  ElMessage.success('草稿已删除')
  if (editing.value?.id === v.id) {
    editMode.value = false
    editing.value = null
    draftCreatedOnEnter.value = false
  }
  await load()
}

async function restoreAsDraft(v: TemplateVersionSummary): Promise<void> {
  if (!template.value) return
  try {
    await ElMessageBox.confirm(
      `基于 v${v.version_number} 创建新草稿？当前已发布版本不受影响。`,
      '恢复为草稿',
      { type: 'warning' },
    )
  } catch { return }
  const created = await api.restoreVersion(template.value.id, v.id)
  ElMessage.success(`已基于 v${v.version_number} 创建草稿 v${created.version_number}`)
  historyOpen.value = false
  await load()
  await loadDraft(created.id)
  draftCreatedOnEnter.value = false
  editMode.value = true
}

function versionTag(v: TemplateVersionSummary): { type: string; text: string } {
  if (v.is_draft) return { type: 'warning', text: '草稿' }
  if (template.value?.current_version_id === v.id) return { type: 'success', text: '当前版本' }
  return { type: 'info', text: '历史' }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <div class="title-left">
        <h3>排班模板</h3>
        <el-tag v-if="!template" size="small" type="info">未配置</el-tag>
        <template v-else>
          <el-tag v-if="currentVersion" size="small" type="success">已发布 v{{ currentVersion.version_number }}</el-tag>
          <el-tag v-else size="small" type="info">未发布</el-tag>
          <span v-if="!editMode && draftVersion" class="draft-inline">
            <el-tag size="small" type="warning">有草稿 v{{ draftVersion.version_number }}</el-tag>
            <span class="dim">{{ fmtDateTime(draftVersion.created_at).slice(-5) }}</span>
            <el-button link type="primary" size="small" @click="openEditor">继续编辑</el-button>
          </span>
        </template>
        <el-tag v-if="editMode" size="small" type="primary" effect="plain">编辑中</el-tag>
      </div>
      <div class="ops">
        <el-button :disabled="editMode" @click="openEditor">编辑模板</el-button>
        <el-button :disabled="!editMode || !template" @click="saveDraft">保存草稿</el-button>
        <el-button type="primary" :disabled="!editMode && !draftVersion" @click="openPublish">发布并应用</el-button>
        <el-button :disabled="!template" @click="historyOpen = true">查看版本历史</el-button>
        <el-button v-if="editMode" @click="cancelEdit">取消</el-button>
      </div>
    </div>

    <el-alert class="rule-tip" type="info" :closable="false" show-icon title="生效与重排规则">
      <div class="rule-line">· 模板按「循环天数」循环展开；生效日期早于今天时，从今天开始排，不回溯历史。</div>
      <div class="rule-line">· 发布后按所选天数（30/90/180/365）重排排班，生效起始日之前的历史排班保持不变。</div>
      <div class="rule-line">· 已存在请假、顶班、换班、代班引用的班次不会被覆盖，会标记为「冲突」待人工处理。</div>
      <div class="rule-line">· 已发布版本只读，修改需新建草稿后再发布；历史版本保留用于回溯。</div>
    </el-alert>

    <el-empty v-if="!template && !editMode" description="本机房尚未配置排班模板">
      <el-button type="primary" @click="openEditor">编辑模板</el-button>
    </el-empty>

    <el-card v-else class="config-card">
      <div class="info-bar">
        <template v-if="editMode">
          <div class="info-item">
            <span class="lbl">生效日期</span>
            <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" size="small" style="width: 150px" />
          </div>
          <div v-if="template" class="info-item">
            <span class="lbl">变更说明</span>
            <el-input v-model="changeNote" size="small" placeholder="简述本次改动（选填）" maxlength="200" style="width: 240px" />
          </div>
          <div class="info-item">
            <span class="lbl">循环周期</span>
            <b>{{ cycleDays || '—' }} 天</b>
          </div>
        </template>
        <template v-else-if="currentDetail">
          <div class="info-item">
            <span class="lbl">生效日期</span>
            <b>{{ currentDetail.effective_from }}</b>
          </div>
          <div class="info-item">
            <span class="lbl">循环周期</span>
            <b>{{ currentDetail.cycle_days }} 天</b>
          </div>
          <div v-if="currentDetail.change_note" class="info-item">
            <span class="lbl">说明</span>
            <span class="dim">{{ currentDetail.change_note }}</span>
          </div>
          <div v-if="draftVersion?.change_note" class="info-item">
            <span class="lbl">草稿说明</span>
            <span class="dim">{{ draftVersion.change_note }}</span>
          </div>
        </template>
        <span v-else class="dim">暂无已发布版本</span>
      </div>

      <div class="shift-cards">
        <div v-for="r in orderedRows" :key="r.shift_def_id" class="shift-card">
          <div class="shift-label">
            <span class="color-dot" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
            <div class="shift-meta">
              <div class="shift-name">
                {{ shiftMap[r.shift_def_id]?.name ?? `班次${r.shift_def_id}` }}
                <el-tag v-if="shiftMap[r.shift_def_id]?.status !== 'active'" size="small" type="info">已停用</el-tag>
              </div>
              <div class="dim">{{ fmtTime(shiftMap[r.shift_def_id]) }} · {{ shiftMap[r.shift_def_id]?.required_count }} 人/班</div>
              <div v-if="editMode" class="shift-hint">
                点击组设起点 · <button class="add-link" type="button" @click="addGroup(r)">+ 加一组</button>
              </div>
            </div>
          </div>
          <div class="gcards">
            <div
              v-for="(group, gi) in r.groups"
              :key="gi"
              class="gcard"
              :class="{ 'is-start': editMode && (r.startIndex ?? 0) === gi, editable: editMode, compact: !editMode }"
              :style="comboStyle(pageColorMap, group)"
              @click="editMode && setStart(r, gi)"
            >
              <template v-if="editMode">
                <span class="gno-badge">{{ gi + 1 }}</span>
                <span class="card-ops">
                  <span v-if="(r.startIndex ?? 0) === gi" class="start-tag">起点</span>
                  <button
                    v-if="r.groups.length > 1"
                    class="gdel"
                    type="button"
                    title="删除该组"
                    @click.stop="removeGroup(r, gi)"
                  >×</button>
                </span>
                <el-select
                  v-model="r.groups[gi]"
                  class="group-select"
                  multiple
                  :multiple-limit="shiftMap[r.shift_def_id]?.required_count ?? 0"
                  size="small"
                  :placeholder="`选${shiftMap[r.shift_def_id]?.required_count ?? 0}人`"
                  @click.stop
                >
                  <el-option
                  v-for="p in persons"
                  :key="p.id"
                  :label="p.status === 'active' ? p.name : `${p.name}（已停用）`"
                  :value="p.id"
                  :disabled="p.status !== 'active'"
                />
                </el-select>
              </template>
              <template v-else>
                <span class="gno-badge">{{ gi + 1 }}</span>
                <span class="names-text" :title="groupNamesMarked(group).join(' / ')">{{ groupNamesMarked(group).join(' / ') }}</span>
              </template>
            </div>
          </div>
        </div>
        <div v-if="!orderedRows.length" class="config-empty">暂无可配置班次，请先在「班次配置」中创建</div>
      </div>

      <div class="pv-wrap">
        <div class="preview-head">
          <span>
            循环预览 {{ PREVIEW_DAYS }} 天
            <span class="dim">· 生效日期 {{ previewStart || '—' }}</span>
          </span>
        </div>
        <div class="preview-scroll">
          <table class="preview-table">
            <thead>
              <tr>
                <th class="date-col">班次</th>
                <th v-for="(row, di) in previewRows" :key="di">
                  <div class="date-str">{{ row.date.slice(5) }}</div>
                  <div class="week-str" :class="{ weekend: row.weekday === '六' || row.weekday === '日' }">周{{ row.weekday }}</div>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, si) in orderedRows" :key="r.shift_def_id">
                <th class="row-head">
                  <span class="color-dot-sm" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
                  {{ shiftMap[r.shift_def_id]?.name }}
                </th>
                <td
                  v-for="(row, di) in previewRows"
                  :key="di"
                  class="cell"
                  :style="comboCellStyle(pageColorMap, row.cells[si]?.ids ?? [])"
                >
                  <span v-for="(n, ni) in (row.cells[si]?.names ?? [])" :key="ni" class="pn">{{ n }}</span>
                </td>
              </tr>
            </tbody>
          </table>
          <div v-if="!previewRows.length" class="preview-empty">请先为每个班次选择人员</div>
        </div>
      </div>
    </el-card>

    <!-- 发布确认 -->
    <el-dialog v-model="publishDialog" title="发布确认" width="520px">
      <div v-if="firstCreate" class="publish-body">
        <div class="publish-title">首次配置将创建模板并立即生效</div>
        <table class="publish-table">
          <tr><td>生效日期</td><td><b>{{ effectiveFrom }}</b></td></tr>
          <tr><td>生成排班</td><td>90 天</td></tr>
        </table>
        <p class="hint">发布后会按当前配置生成未来 90 天排班，此后可在本页继续调整。</p>
      </div>
      <div v-else-if="publishPreview" class="publish-body">
        <div class="publish-title">
          即将发布 <b>v{{ publishTargetNumber }}</b> 并设为当前版本，覆盖未来排班
        </div>
        <el-form label-width="90px" inline style="margin: 12px 0">
          <el-form-item label="排未来">
            <el-radio-group v-model="publishDays" @change="refreshPublishPreview">
              <el-radio v-for="d in DAYS_OPTIONS" :key="d" :value="d">{{ d }} 天</el-radio>
            </el-radio-group>
          </el-form-item>
        </el-form>
        <table class="publish-table">
          <tr>
            <td>版本生效</td>
            <td>
              <b>{{ publishPreview.preset_effective_from }}</b>
              <span v-if="publishPreview.skipped_past_days > 0" class="dim" style="margin-left: 8px">
                （跳过已过 {{ publishPreview.skipped_past_days }} 天）
              </span>
            </td>
          </tr>
          <tr><td>实际展开</td><td>{{ publishPreview.actual_start }} → <b>{{ publishPreview.end_date }}</b>（{{ publishDays }} 天）</td></tr>
          <tr><td>排班条目</td><td>约 <b>{{ publishPreview.coverage_count }}</b> 条</td></tr>
          <tr v-if="publishPreview.conflict_count > 0">
            <td>冲突提示</td>
            <td class="warn-text">约 <b>{{ publishPreview.conflict_count }}</b> 个班次含业务引用（{{ publishPreview.conflict_days }} 天）会被标记冲突，不会自动改人</td>
          </tr>
        </table>
        <p class="hint">发布后此版本不可删除；历史版本保留用于回溯。</p>
      </div>
      <div v-else class="publish-loading">加载预览中...</div>
      <template #footer>
        <el-button @click="publishDialog = false">取消</el-button>
        <el-button type="primary" :loading="publishLoading" @click="confirmPublish">确认发布</el-button>
      </template>
    </el-dialog>

    <!-- 版本历史抽屉 -->
    <el-drawer v-model="historyOpen" title="版本历史" size="420px">
      <div class="timeline">
        <div v-for="v in versionsDesc" :key="v.id" class="tl-item">
          <div class="tl-dot" :class="{ current: template?.current_version_id === v.id, draft: v.is_draft }" />
          <div class="tl-body">
            <div class="tl-head">
              <span class="tl-ver">v{{ v.version_number }}</span>
              <el-tag size="small" :type="versionTag(v).type">{{ versionTag(v).text }}</el-tag>
            </div>
            <div class="dim">生效 {{ v.effective_from }} · 循环 {{ v.cycle_days }} 天</div>
            <div class="dim">创建于 {{ fmtDateTime(v.created_at) }}</div>
            <div v-if="v.change_note" class="tl-note">说明：{{ v.change_note }}</div>
            <div class="tl-ops">
              <el-button link type="primary" size="small" @click="openView(v)">查看</el-button>
              <el-button v-if="v.is_draft" link type="primary" size="small" @click="editDraftFromHistory(v)">编辑</el-button>
              <el-button v-if="v.is_draft" link type="danger" size="small" @click="deleteDraftVersion(v)">删除</el-button>
              <el-button
                v-if="!v.is_draft"
                link
                type="warning"
                size="small"
                :disabled="!!draftVersion"
                :title="draftVersion ? '已有未发布草稿，请先发布或放弃' : ''"
                @click="restoreAsDraft(v)"
              >恢复为草稿</el-button>
            </div>
          </div>
        </div>
        <div v-if="!versionsDesc.length" class="config-empty">暂无版本</div>
      </div>
    </el-drawer>

    <!-- 版本只读查看 -->
    <el-dialog v-model="viewOpen" title="版本详情" width="900px">
      <div v-if="viewVersion" class="view-detail">
        <div style="margin-bottom: 12px">
          <el-tag size="small" :type="versionTag(viewVersion).type">{{ versionTag(viewVersion).text }}</el-tag>
          <span class="dim" style="margin-left: 8px">
            v{{ viewVersion.version_number }} · 生效 {{ viewVersion.effective_from }} · 循环 {{ viewVersion.cycle_days }} 天
          </span>
          <span v-if="viewVersion.change_note" class="dim" style="margin-left: 8px">· {{ viewVersion.change_note }}</span>
        </div>
        <div class="shift-cards">
          <div v-for="r in orderedViewRows" :key="r.shift_def_id" class="shift-card">
            <div class="shift-label">
              <span class="color-dot" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
              <div class="shift-meta">
                <div class="shift-name">
                  {{ shiftMap[r.shift_def_id]?.name ?? `班次${r.shift_def_id}` }}
                  <el-tag v-if="shiftMap[r.shift_def_id]?.status !== 'active'" size="small" type="info">已停用</el-tag>
                </div>
                <div class="dim">{{ fmtTime(shiftMap[r.shift_def_id]) }} · {{ r.groups.length }} 组循环</div>
              </div>
            </div>
            <div class="gcards">
              <div
                v-for="(group, gi) in r.groups"
                :key="gi"
                class="gcard compact"
                :style="comboStyle(viewColorMap, group)"
              >
                <span class="gno-badge">{{ gi + 1 }}</span>
                <span class="names-text" :title="groupNamesMarked(group).join(' / ')">{{ groupNamesMarked(group).join(' / ') }}</span>
              </div>
            </div>
          </div>
        </div>
        <div class="pv-wrap">
          <div class="preview-head">
            <span>循环预览 {{ PREVIEW_DAYS }} 天 <span class="dim">· 生效日期 {{ viewVersion.effective_from }}</span></span>
          </div>
          <div class="preview-scroll">
            <table class="preview-table">
              <thead>
                <tr>
                  <th class="date-col">班次</th>
                  <th v-for="(row, di) in viewPreviewRows" :key="di">
                    <div class="date-str">{{ row.date.slice(5) }}</div>
                    <div class="week-str" :class="{ weekend: row.weekday === '六' || row.weekday === '日' }">周{{ row.weekday }}</div>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(r, si) in orderedViewRows" :key="r.shift_def_id">
                  <th class="row-head">
                    <span class="color-dot-sm" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
                    {{ shiftMap[r.shift_def_id]?.name }}
                  </th>
                  <td
                    v-for="(row, di) in viewPreviewRows"
                    :key="di"
                    class="cell"
                    :style="comboCellStyle(viewColorMap, row.cells[si]?.ids ?? [])"
                  >
                    <span v-for="(n, ni) in (row.cells[si]?.names ?? [])" :key="ni" class="pn">{{ n }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.title-left { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.title-left h3 { margin: 0; }
.ops { display: flex; gap: 6px; flex-wrap: wrap; }
.dim { color: #909399; font-size: 12px; }
.dim-sm { color: #909399; font-size: 11px; font-weight: normal; }
.draft-inline { display: inline-flex; align-items: center; gap: 6px; }

.rule-tip { margin-bottom: 12px; }
.rule-line { font-size: 12px; line-height: 20px; }

.config-card { margin-bottom: 12px; }
.info-bar {
  display: flex; align-items: center; gap: 20px; flex-wrap: wrap;
  padding: 8px 12px; margin-bottom: 12px;
  background: #fafbfc; border: 1px solid #ebeef5; border-radius: 6px;
}
.info-item { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.info-item .lbl { color: #909399; }

.shift-cards { display: flex; flex-direction: column; gap: 8px; }
.shift-card {
  display: flex; align-items: stretch; gap: 12px;
  background: #fff; border: 1px solid #ebeef5; border-radius: 6px; padding: 8px 12px;
}
.shift-label { display: flex; align-items: flex-start; gap: 6px; width: 170px; flex: none; padding-top: 4px; }
.shift-meta { min-width: 0; }
.shift-meta .dim { white-space: nowrap; }
.shift-name { font-weight: 500; font-size: 14px; }
.shift-hint { margin-top: 2px; font-size: 12px; color: #409eff; }
.color-dot { width: 8px; height: 8px; border-radius: 50%; flex: none; margin-top: 6px; }
.color-dot-sm { display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 4px; vertical-align: middle; }
.gcards { display: flex; flex-wrap: nowrap; align-items: stretch; gap: 8px; flex: 1; min-width: 0; overflow-x: auto; padding-top: 8px; padding-bottom: 2px; }
.gcard {
  box-sizing: border-box;
  flex: 1 1 0; min-width: 96px; max-width: 220px; min-height: 64px;
  display: flex; flex-direction: column; justify-content: center; gap: 4px;
  padding: 4px 8px; border: 1px solid #dcdfe6; border-left: 3px solid var(--g, #dcdfe6);
  border-radius: 6px; background: #fff;
}
.gcard.editable { position: relative; cursor: pointer; padding: 10px 6px 4px; min-width: 160px; min-height: 40px; }
.gcard.editable:hover { background: #f5f9ff; }
.gcard.is-start { box-shadow: inset 0 0 0 1px var(--g); }
.gno-badge { position: absolute; top: -7px; left: 6px; background: #fff; padding: 0 4px; font-size: 11px; line-height: 14px; color: #909399; font-family: ui-monospace, Menlo, Consolas, monospace; }
.card-ops { position: absolute; top: -7px; right: 6px; display: flex; align-items: center; gap: 4px; background: #fff; padding: 0 4px; line-height: 14px; }
.card-ops .start-tag { margin-left: 0; padding: 0 4px; font-size: 11px; line-height: 14px; }
.start-tag { margin-left: auto; padding: 0 6px; border: 1px solid #dcdfe6; border-radius: 10px; background: #f4f4f5; color: #303133; font-size: 12px; line-height: 18px; }
.gdel { border: 0; background: transparent; color: #909399; cursor: pointer; font-size: 12px; line-height: 1; padding: 0 2px; }
.gdel:hover { color: #f56c6c; }
.gcard.compact { position: relative; flex-direction: row; align-items: center; min-height: 34px; }
.names-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; color: #303133; }
.group-select { width: 100%; }
.group-select :deep(.el-select__tags),
.group-select :deep(.el-select__selection),
.group-select :deep(.el-select__selected-item) { flex-wrap: nowrap; }
.group-select :deep(.el-tag) { max-width: 100%; padding: 0 4px; }
.group-select :deep(.el-tag__content),
.group-select :deep(.el-select__tags-text) { overflow: hidden; text-overflow: ellipsis; }
.shift-hint { color: #909399; }
.add-link { padding: 0; border: 0; background: transparent; color: #409eff; font-size: 12px; cursor: pointer; }
.add-link:hover { color: #66b1ff; }
.config-empty { padding: 20px; text-align: center; color: #c0c4cc; font-size: 13px; }

.pv-wrap { border-top: 1px dashed #ebeef5; margin-top: 12px; padding-top: 10px; }
.preview-head {
  display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 8px; padding: 8px 12px; background: #fafbfc; border-radius: 4px; border: 1px solid #ebeef5;
}
.preview-scroll { border: 1px solid #ebeef5; border-radius: 6px; overflow-x: auto; }
.preview-table { width: 100%; min-width: 620px; border-collapse: collapse; font-size: 12px; table-layout: fixed; }
.preview-table th, .preview-table td { border-bottom: 1px solid #ebeef5; padding: 4px; text-align: center; vertical-align: middle; }
.preview-table tr:last-child th, .preview-table tr:last-child td { border-bottom: 0; }
.preview-table thead th { background: #fafbfc; font-weight: 500; white-space: nowrap; font-size: 12px; color: #606266; }
.date-col { width: 62px; }
.preview-table tbody th { width: 62px; text-align: left; font-weight: 500; font-size: 12px; color: #303133; white-space: nowrap; }
.date-str { font-weight: 500; color: #303133; font-size: 12px; }
.week-str { font-size: 11px; color: #909399; }
.week-str.weekend { color: #e6a23c; }
.cell { height: 44px; }
.cell .pn { display: block; font-size: 12px; color: #303133; }
.preview-empty { padding: 20px; text-align: center; color: #c0c4cc; font-size: 13px; }
.warn-text { color: #e6a23c; }

.publish-title { font-weight: 600; font-size: 14px; margin-bottom: 8px; }
.publish-table { width: 100%; margin: 8px 0; font-size: 13px; line-height: 1.9; }
.publish-table td:first-child { color: #909399; padding-right: 12px; white-space: nowrap; }
.hint { color: #909399; font-size: 12px; margin: 0; }
.publish-loading { text-align: center; color: #909399; padding: 24px 0; }

/* 时间线 */
.timeline { display: flex; flex-direction: column; gap: 4px; }
.tl-item { display: flex; gap: 12px; padding: 10px 0; border-bottom: 1px dashed #ebeef5; }
.tl-dot { width: 12px; height: 12px; border-radius: 50%; background: #c0c4cc; flex: none; margin-top: 4px; }
.tl-dot.current { background: #67c23a; }
.tl-dot.draft { background: #e6a23c; }
.tl-body { flex: 1; }
.tl-head { display: flex; align-items: center; gap: 8px; margin-bottom: 2px; }
.tl-ver { font-weight: 600; font-size: 14px; }
.tl-ops { margin-top: 6px; display: flex; gap: 4px; flex-wrap: wrap; }
.tl-note { margin-top: 2px; font-size: 12px; color: #606266; }
.view-detail { font-size: 13px; }
</style>
