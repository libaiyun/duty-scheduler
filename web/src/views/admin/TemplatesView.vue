<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type {
  PersonOut, ShiftOut, TemplateOut, TemplateVersionOut, TemplateVersionSummary,
} from '@/api/types'

/** UI 内部结构：每个班次一行，每组是一个人员数组 */
type Group = number[]
type ShiftRow = { shift_def_id: number; groups: Group[]; startIndex: number }

const template = ref<TemplateOut | null>(null)
const noTemplate = ref(false)
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])
const currentDetail = ref<TemplateVersionOut | null>(null)

// 草稿编辑器
const editorOpen = ref(false)
const createMode = ref(false)
const nameInput = ref('')
const activeTab = ref<'config' | 'preview'>('config')
const editing = ref<TemplateVersionOut | null>(null)
const effectiveFrom = ref(dayjs().format('YYYY-MM-DD'))
const changeNote = ref('')
const rows = ref<ShiftRow[]>([])

// 发布确认
const publishDialog = ref(false)
const publishDays = ref(90)
const publishPreview = ref<{ actual_start: string; end_date: string; skipped_past_days: number; coverage_count: number; conflict_count: number; conflict_days: number; preset_effective_from: string } | null>(null)
const publishLoading = ref(false)
const DAYS_OPTIONS = [30, 90, 180, 365]

// 版本历史抽屉 + 只读查看
const historyOpen = ref(false)
const viewVersion = ref<TemplateVersionOut | null>(null)
const viewOpen = ref(false)

const shiftMap = computed<Record<number, ShiftOut>>(() =>
  Object.fromEntries(shifts.value.map((s) => [s.id, s])),
)
const personMap = computed<Record<number, string>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p.name])),
)
const versionsDesc = computed<TemplateVersionSummary[]>(() =>
  [...(template.value?.versions ?? [])].sort((a, b) => b.version_number - a.version_number),
)
// 当前真正生效的版本：已发布且 effective_from <= 今天 中版本号最大者
const effectiveVersion = computed<TemplateVersionSummary | null>(() => {
  const today = dayjs().format('YYYY-MM-DD')
  return [...(template.value?.versions ?? [])]
    .filter((v) => !v.is_draft && v.effective_from <= today)
    .sort((a, b) => b.version_number - a.version_number)[0] ?? null
})
// 最新发布的版本（可能是未来生效）
const latestPublished = computed<TemplateVersionSummary | null>(() =>
  versionsDesc.value.find((v) => !v.is_draft) ?? null,
)

const cycleDays = computed<number>(() => {
  const gcd = (a: number, b: number): number => (b === 0 ? a : gcd(b, a % b))
  const lcm = (a: number, b: number): number => (a * b) / gcd(a, b)
  if (!rows.value.length) return 0
  const lens = rows.value.map((r) => Math.max(1, r.groups.length))
  let acc = lens[0]
  for (const l of lens.slice(1)) acc = lcm(acc, l)
  return acc
})

const weekCN = ['日', '一', '二', '三', '四', '五', '六']
const previewRows = computed(() => {
  if (!rows.value.length || !cycleDays.value || !effectiveFrom.value) return []
  const start = dayjs(effectiveFrom.value)
  const out: {
    date: string
    weekday: string
    warn: boolean
    cells: { names: string[]; warn: boolean }[]
  }[] = []
  for (let d = 0; d < cycleDays.value; d++) {
    const date = start.add(d, 'day')
    const dayGroups: Group[] = rows.value.map((r) => {
      const len = r.groups.length
      if (!len) return []
      const seqIdx = ((r.startIndex ?? 0) + d) % len
      return r.groups[seqIdx] ?? []
    })
    const counts = new Map<number, number>()
    for (const grp of dayGroups) {
      for (const pid of grp) {
        if (pid) counts.set(pid, (counts.get(pid) ?? 0) + 1)
      }
    }
    const warn = [...counts.values()].some((c) => c > 1)
    const cells = dayGroups.map((grp) => ({
      names: grp.map((pid) => personMap.value[pid] ?? '未选'),
      warn: grp.some((pid) => pid !== 0 && (counts.get(pid) ?? 0) > 1),
    }))
    out.push({ date: date.format('YYYY-MM-DD'), weekday: weekCN[date.day()], warn, cells })
  }
  return out
})

const orderedRows = computed(() =>
  [...rows.value].sort((a, b) => {
    const sa = shiftMap.value[a.shift_def_id]
    const sb = shiftMap.value[b.shift_def_id]
    if (!sa || !sb) return 0
    return sa.start_time < sb.start_time ? -1 : 1
  }),
)

function fmtTime(s: ShiftOut): string {
  return `${s.start_time.slice(0, 5)}-${s.end_time <= s.start_time ? '次日' : ''}${s.end_time.slice(0, 5)}`
}

function versionToRows(v: TemplateVersionOut): ShiftRow[] {
  return v.shifts.map((s) => ({
    shift_def_id: s.shift_def_id,
    groups: s.sequence.map((g) => [...g.persons]),
    startIndex: 0,
  }))
}

function emptyRows(): ShiftRow[] {
  return shifts.value.map((s) => ({
    shift_def_id: s.id,
    groups: [Array(s.required_count).fill(0)],
    startIndex: 0,
  }))
}

async function load(): Promise<void> {
  const [sh, ps] = await Promise.all([api.shifts(), api.persons()])
  shifts.value = sh.filter((s) => s.status === 'active').sort((a, b) => (a.start_time < b.start_time ? -1 : 1))
  persons.value = ps.filter((p) => p.status === 'active' && p.role !== 'admin')
  const tpl = await api.template()
  if (!tpl) {
    template.value = null
    noTemplate.value = true
    currentDetail.value = null
    return
  }
  template.value = tpl
  noTemplate.value = false
  const today = dayjs().format('YYYY-MM-DD')
  const eff = tpl.versions
    .filter((v) => !v.is_draft && v.effective_from <= today)
    .sort((a, b) => b.version_number - a.version_number)[0]
  const showId = eff?.id ?? tpl.current_version_id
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

/** 创建初始模板（机房尚无模板时） */
function openCreate(): void {
  createMode.value = true
  activeTab.value = 'config'
  nameInput.value = '默认排班配方'
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  rows.value = emptyRows()
  editorOpen.value = true
}

async function submitCreate(): Promise<void> {
  if (!nameInput.value.trim()) { ElMessage.warning('请填写模板名称'); return }
  const missing = allFilled()
  if (missing) { ElMessage.warning(missing); return }
  await api.createTemplate({
    name: nameInput.value.trim(), description: null,
    effective_from: effectiveFrom.value, shifts: rowsPayload(),
  })
  ElMessage.success('已创建初始模板并生成 90 天排班')
  editorOpen.value = false
  createMode.value = false
  await load()
}

/** 打开草稿编辑器：有草稿则载入，否则从 current 复制创建新草稿 */
async function openEditor(): Promise<void> {
  if (!template.value) return
  activeTab.value = 'config'
  let draftId = template.value.draft_version?.id ?? null
  if (!draftId && template.value.current_version_id && currentDetail.value) {
    const created = await api.createVersion(template.value.id, {
      effective_from: dayjs().format('YYYY-MM-DD'),
      shifts: currentDetail.value.shifts.map((s) => ({
        shift_def_id: s.shift_def_id,
        sequence: s.sequence.map((g) => ({ persons: [...g.persons] })),
      })),
    })
    draftId = created.id
  }
  if (!draftId) {
    // 没有 current 也没有草稿（极端）：直接建空草稿
    const created = await api.createVersion(template.value.id, {
      effective_from: dayjs().format('YYYY-MM-DD'),
      shifts: emptyRows().map((r) => ({ shift_def_id: r.shift_def_id, sequence: r.groups.map((g) => ({ persons: g })) })),
    })
    draftId = created.id
  }
  await loadDraft(draftId)
  editorOpen.value = true
}

async function loadDraft(versionId: number): Promise<void> {
  if (!template.value) return
  const v = await api.getVersion(template.value.id, versionId)
  editing.value = v
  effectiveFrom.value = v.effective_from
  changeNote.value = v.change_note ?? ''
  rows.value = versionToRows(v)
}

function addGroup(row: ShiftRow): void {
  const shift = shiftMap.value[row.shift_def_id]
  if (!shift) return
  row.groups.push(Array(shift.required_count).fill(0))
}

function removeGroup(row: ShiftRow, idx: number): void {
  row.groups.splice(idx, 1)
  if (idx < row.startIndex) row.startIndex -= 1
  if (row.groups.length === 0) {
    const shift = shiftMap.value[row.shift_def_id]
    if (shift) row.groups.push(Array(shift.required_count).fill(0))
  }
  if (row.startIndex >= row.groups.length) row.startIndex = 0
}

function setStart(row: ShiftRow, idx: number): void {
  row.startIndex = idx
}

function personName(pid: number): string {
  if (!pid) return '未选'
  return personMap.value[pid] ?? `#${pid}`
}

function groupFilled(group: Group): boolean {
  return group.every((p) => p !== 0 && p !== null && p !== undefined)
}

function allFilled(): string | null {
  for (const r of rows.value) {
    for (const g of r.groups) {
      if (!groupFilled(g)) {
        const sh = shiftMap.value[r.shift_def_id]
        return `班次「${sh?.name ?? ''}」有岗位未选择人员`
      }
    }
  }
  return null
}

async function saveDraft(): Promise<void> {
  if (!template.value || !editing.value) return
  const missing = allFilled()
  if (missing) { ElMessage.warning(missing); return }
  await api.patchVersion(template.value.id, editing.value.id, {
    effective_from: effectiveFrom.value,
    shifts: rowsPayload(),
    change_note: changeNote.value || null,
  })
  ElMessage.success('草稿已保存')
  await load()
  await loadDraft(editing.value.id)
}

async function discardDraft(): Promise<void> {
  if (!template.value || !editing.value) return
  try {
    await ElMessageBox.confirm('确定放弃这份未发布的草稿吗？', '放弃草稿', { type: 'warning' })
  } catch { return }
  await api.deleteVersion(template.value.id, editing.value.id)
  ElMessage.success('草稿已删除')
  editorOpen.value = false
  editing.value = null
  await load()
}

async function openPublish(): Promise<void> {
  if (!template.value || !editing.value) return
  const missing = allFilled()
  if (missing) { ElMessage.warning(missing); return }
  publishDays.value = 90
  publishDialog.value = true
  await refreshPublishPreview()
}

async function refreshPublishPreview(): Promise<void> {
  if (!template.value || !editing.value) return
  publishPreview.value = await api.previewVersion(template.value.id, editing.value.id, publishDays.value)
}

async function confirmPublish(): Promise<void> {
  if (!template.value || !editing.value) return
  publishLoading.value = true
  try {
    // 先保存草稿内容再发布
    await api.patchVersion(template.value.id, editing.value.id, {
      effective_from: effectiveFrom.value,
      shifts: rowsPayload(),
      change_note: changeNote.value || null,
    })
    const res = await api.publishVersion(template.value.id, editing.value.id, publishDays.value)
    const note = res.actual_start !== effectiveFrom.value
      ? `（实际从 ${res.actual_start} 开始）`
      : ''
    if (res.conflict_count > 0) {
      ElMessage.warning(`已发布 v${res.version_number}：${res.conflict_count} 个班次冲突被跳过${note}`)
    } else {
      ElMessage.success(`已发布 v${res.version_number} 并重排 ${res.days} 天排班${note}`)
    }
    publishDialog.value = false
    editorOpen.value = false
    editing.value = null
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

async function restoreAsDraft(v: TemplateVersionSummary): Promise<void> {
  if (!template.value) return
  const created = await api.restoreVersion(template.value.id, v.id)
  ElMessage.success(`已基于 v${v.version_number} 创建草稿 v${created.version_number}`)
  historyOpen.value = false
  await load()
  await loadDraft(created.id)
  editorOpen.value = true
}

function versionTag(v: TemplateVersionSummary): { type: string; text: string } {
  if (v.is_draft) return { type: 'warning', text: '草稿' }
  if (effectiveVersion.value?.id === v.id) return { type: 'success', text: '当前生效' }
  if (latestPublished.value?.id === v.id) return { type: 'info', text: '最新发布' }
  return { type: 'info', text: '历史' }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>排班模板 · 版本历史</h3>
      <el-button type="primary" @click="noTemplate ? openCreate() : openEditor()">
        {{ noTemplate ? '创建初始模板' : '编辑配方' }}
      </el-button>
    </div>

    <el-empty v-if="noTemplate" description="机房尚未配置排班模板，点击右上角创建">
      <el-button type="primary" @click="openCreate">创建初始模板</el-button>
    </el-empty>

    <el-card v-if="template" class="tpl">
      <div class="head">
        <div class="meta">
          <span class="preset-name">{{ template.name }}</span>
          <template v-if="effectiveVersion">
            <el-tag size="small" type="success">当前生效 v{{ effectiveVersion.version_number }}</el-tag>
            <span class="dim">循环周期 {{ effectiveVersion.cycle_days }} 天 · 生效 {{ effectiveVersion.effective_from }}</span>
          </template>
          <span v-else class="dim">暂无生效版本</span>
          <el-tag
            v-if="latestPublished && latestPublished.id !== effectiveVersion?.id"
            size="small" type="info"
          >
            最新发布 v{{ latestPublished.version_number }}（{{ latestPublished.effective_from }} 生效）
          </el-tag>
          <el-tag v-if="template.has_draft" size="small" type="warning" style="margin-left:4px">
            有未发布草稿 v{{ template.draft_version?.version_number }}
          </el-tag>
        </div>
        <div class="ops">
          <el-button size="small" @click="historyOpen = true">版本历史</el-button>
        </div>
      </div>

      <!-- 当前版本序列只读展示 -->
      <div v-if="currentDetail" class="seq-caption">
        当前生效配方 v{{ currentDetail.version_number }}
        <span v-if="currentDetail.change_note" class="dim">· {{ currentDetail.change_note }}</span>
      </div>
      <div v-if="currentDetail" class="shift-cards">
        <div v-for="s in currentDetail.shifts" :key="s.shift_def_id" class="shift-card">
          <div class="shift-label">
            <span class="color-dot" :style="{ background: shiftMap[s.shift_def_id]?.color ?? '#409eff' }" />
            {{ shiftMap[s.shift_def_id]?.name ?? `班次${s.shift_def_id}` }}
            <span class="dim">({{ fmtTime(shiftMap[s.shift_def_id]) }} · {{ s.sequence.length }}组循环)</span>
          </div>
          <div class="seq-flow">
            <span v-for="(g, gi) in s.sequence" :key="gi" class="seq-node" :class="{ filled: groupFilled(g.persons) }">
              <span v-for="(pid, pi) in g.persons" :key="pi" class="name-chip">
                {{ personName(pid) }}
                <span v-if="pi < g.persons.length - 1">/</span>
              </span>
              <span v-if="gi < s.sequence.length - 1" class="arrow">→</span>
            </span>
          </div>
        </div>
      </div>
    </el-card>

    <!-- 草稿编辑器 -->
    <el-dialog v-model="editorOpen" :title="createMode ? '创建初始排班配方' : '编辑配方（草稿）'" width="960px" top="3vh">
      <el-tabs v-model="activeTab" class="dialog-tabs">
        <el-tab-pane label="序列配置" name="config">
          <el-form label-width="90px" inline>
            <el-form-item v-if="createMode" label="模板名称" required>
              <el-input v-model="nameInput" placeholder="如：常规排班" maxlength="80" style="width:220px" />
            </el-form-item>
            <el-form-item label="生效日期">
              <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
            </el-form-item>
            <el-form-item v-if="!createMode" label="变更说明">
              <el-input v-model="changeNote" placeholder="简述本次改动（选填）" maxlength="200" style="width: 260px" />
            </el-form-item>
            <el-form-item label="循环周期">
              <el-tag type="info" effect="plain">LCM {{ cycleDays || '自动计算' }} 天</el-tag>
              <span class="dim" style="margin-left: 8px">（系统自动计算，不填）</span>
            </el-form-item>
          </el-form>
          <div class="shift-edit-list">
            <div v-for="r in rows" :key="r.shift_def_id" class="shift-edit-card">
              <div class="shift-head">
                <span class="color-dot" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
                <strong>{{ shiftMap[r.shift_def_id]?.name }}</strong>
                <span class="dim">{{ fmtTime(shiftMap[r.shift_def_id]) }} · 每班次 {{ shiftMap[r.shift_def_id]?.required_count }} 人</span>
              </div>
              <div class="groups-wrap">
                <div class="start-hint">点击任意一组，把它设为「生效日起点」（第 1 天由它上）</div>
                <div
                  v-for="(group, gi) in r.groups"
                  :key="gi"
                  class="group-row"
                  :class="{ 'is-start': (r.startIndex ?? 0) === gi }"
                  @click="setStart(r, gi)"
                >
                  <span class="group-label">
                    第 {{ gi + 1 }} 组
                    <el-tag v-if="(r.startIndex ?? 0) === gi" size="small" type="success" effect="plain" class="start-badge">起点</el-tag>
                  </span>
                  <div class="person-inputs" @click.stop>
                    <el-select
                      v-for="(pid, pi) in group"
                      :key="pi"
                      v-model="group[pi]"
                      size="small"
                      :placeholder="`选${pi + 1}人`"
                      style="width: 110px"
                    >
                      <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
                    </el-select>
                  </div>
                  <el-button v-if="r.groups.length > 1" text type="danger" size="small" @click.stop="removeGroup(r, gi)">删</el-button>
                </div>
                <el-button class="add-group" text type="primary" size="small" @click="addGroup(r)">+ 加一组</el-button>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane :label="`展开预览 · LCM ${cycleDays || 0} 天`" name="preview">
          <div class="preview-head">
            <span class="dim">基于生效日期 {{ effectiveFrom }} 推算，完整循环一次共 {{ cycleDays || 0 }} 天</span>
            <span class="warn-legend">红底 = 同一人同日上了两个班</span>
            <el-button link type="primary" size="small" @click="activeTab = 'config'">← 返回配置修改</el-button>
          </div>
          <div class="preview-scroll">
            <table class="preview-table">
              <thead>
                <tr>
                  <th class="date-col">日期 / 星期</th>
                  <th v-for="r in orderedRows" :key="r.shift_def_id">
                    <span class="color-dot-sm" :style="{ background: shiftMap[r.shift_def_id]?.color ?? '#409eff' }" />
                    {{ shiftMap[r.shift_def_id]?.name }}
                    <span class="dim-sm">({{ fmtTime(shiftMap[r.shift_def_id]) }})</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, ri) in previewRows" :key="ri">
                  <td class="date-cell" :class="{ 'date-warn': row.warn }">
                    <div class="date-str">{{ row.date.slice(5) }}</div>
                    <div class="week-str" :class="{ weekend: row.weekday === '六' || row.weekday === '日' }">周{{ row.weekday }}</div>
                  </td>
                  <td v-for="(cell, si) in row.cells" :key="si" class="name-cell" :class="{ 'cell-warn': cell.warn }">
                    <span v-for="(n, ni) in cell.names" :key="ni" class="name-chip-sm" :class="{ 'chip-warn': cell.warn }">{{ n }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-if="!previewRows.length" class="preview-empty">请先完整填写每个班次的人员</div>
          </div>
        </el-tab-pane>
      </el-tabs>

      <template #footer>
        <template v-if="createMode">
          <el-button @click="editorOpen = false">取消</el-button>
          <el-button v-if="activeTab === 'config'" type="success" plain @click="activeTab = 'preview'">预览展开 →</el-button>
          <el-button type="primary" @click="submitCreate">创建</el-button>
        </template>
        <template v-else>
          <el-button type="danger" plain @click="discardDraft">放弃草稿</el-button>
          <el-button @click="saveDraft">保存草稿</el-button>
          <el-button v-if="activeTab === 'config'" type="success" plain @click="activeTab = 'preview'">预览展开 →</el-button>
          <el-button type="primary" @click="openPublish">发布并应用</el-button>
        </template>
      </template>
    </el-dialog>

    <!-- 发布确认 -->
    <el-dialog v-model="publishDialog" title="发布确认" width="520px" @open="refreshPublishPreview">
      <div v-if="publishPreview && editing" style="font-size:14px">
        <div style="font-weight:600;margin-bottom:8px">
          即将发布草稿 <b>v{{ editing.version_number }}</b> 并设为当前生效版本，覆盖未来排班
        </div>
        <el-form label-width="90px" inline style="margin:12px 0">
          <el-form-item label="排未来">
            <el-radio-group v-model="publishDays" @change="refreshPublishPreview">
              <el-radio v-for="d in DAYS_OPTIONS" :key="d" :value="d">{{ d }} 天</el-radio>
            </el-radio-group>
          </el-form-item>
        </el-form>
        <table style="margin:8px 0;font-size:13px;line-height:1.9;width:100%">
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">版本生效</td><td><b>{{ publishPreview.preset_effective_from }}</b><span v-if="publishPreview.skipped_past_days > 0" style="color:#909399;font-size:12px;margin-left:8px">（跳过已过 {{ publishPreview.skipped_past_days }} 天）</span></td></tr>
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">实际展开</td><td>{{ publishPreview.actual_start }} → <b>{{ publishPreview.end_date }}</b>（{{ publishDays }} 天）</td></tr>
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">排班条目</td><td>约 <b>{{ publishPreview.coverage_count }}</b> 条</td></tr>
          <tr v-if="publishPreview.conflict_count > 0">
            <td style="color:#909399;padding-right:12px;white-space:nowrap">冲突提示</td>
            <td style="color:#e6a23c">约 <b>{{ publishPreview.conflict_count }}</b> 个班次含业务引用（{{ publishPreview.conflict_days }} 天）会被标记冲突，不会自动改人</td>
          </tr>
        </table>
        <p style="color:#909399;font-size:12px;margin:0">发布后此版本不可删除；历史版本保留用于回溯。</p>
      </div>
      <div v-else style="text-align:center;color:#909399;padding:24px 0">加载预览中...</div>
      <template #footer>
        <el-button @click="publishDialog = false">取消</el-button>
        <el-button type="primary" :loading="publishLoading" @click="confirmPublish">确认发布</el-button>
      </template>
    </el-dialog>

    <!-- 版本历史抽屉 -->
    <el-drawer v-model="historyOpen" title="版本历史" size="420px">
      <div class="timeline">
        <div v-for="v in versionsDesc" :key="v.id" class="tl-item">
          <div class="tl-dot" :class="{ current: v.is_current, draft: v.is_draft }" />
          <div class="tl-body">
            <div class="tl-head">
              <span class="tl-ver">v{{ v.version_number }}</span>
              <el-tag size="small" :type="versionTag(v).type">{{ versionTag(v).text }}</el-tag>
            </div>
            <div class="dim">生效 {{ v.effective_from }} · 循环 {{ v.cycle_days }} 天</div>
            <div v-if="v.change_note" class="tl-note">说明：{{ v.change_note }}</div>
            <div class="tl-ops">
              <el-button link type="primary" size="small" @click="openView(v)">查看</el-button>
              <el-button v-if="v.is_draft" link type="primary" size="small" @click="loadDraft(v.id); editorOpen = true">编辑</el-button>
              <el-button v-if="v.is_draft" link type="danger" size="small" @click="discardDraft">删除</el-button>
              <el-button v-if="!v.is_draft" link type="warning" size="small" @click="restoreAsDraft(v)">恢复为草稿</el-button>
            </div>
          </div>
        </div>
      </div>
    </el-drawer>

    <!-- 版本只读查看 -->
    <el-dialog v-model="viewOpen" title="版本详情" width="720px">
      <div v-if="viewVersion" class="view-detail">
        <div style="margin-bottom:12px">
          <el-tag size="small" :type="versionTag(viewVersion).type">{{ versionTag(viewVersion).text }}</el-tag>
          <span class="dim" style="margin-left:8px">v{{ viewVersion.version_number }} · 生效 {{ viewVersion.effective_from }} · 循环 {{ viewVersion.cycle_days }} 天</span>
          <span v-if="viewVersion.change_note" class="dim" style="margin-left:8px">· {{ viewVersion.change_note }}</span>
        </div>
        <div class="shift-cards">
          <div v-for="s in viewVersion.shifts" :key="s.shift_def_id" class="shift-card">
            <div class="shift-label">
              <span class="color-dot" :style="{ background: shiftMap[s.shift_def_id]?.color ?? '#409eff' }" />
              {{ shiftMap[s.shift_def_id]?.name ?? `班次${s.shift_def_id}` }}
              <span class="dim">({{ fmtTime(shiftMap[s.shift_def_id]) }} · {{ s.sequence.length }}组循环)</span>
            </div>
            <div class="seq-flow">
              <span v-for="(g, gi) in s.sequence" :key="gi" class="seq-node" :class="{ filled: groupFilled(g.persons) }">
                <span v-for="(pid, pi) in g.persons" :key="pi" class="name-chip">
                  {{ personName(pid) }}
                  <span v-if="pi < g.persons.length - 1">/</span>
                </span>
                <span v-if="gi < s.sequence.length - 1" class="arrow">→</span>
              </span>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.tpl { margin-bottom: 12px; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.preset-name { font-weight: 600; font-size: 15px; }
.dim { color: #909399; font-size: 12px; }
.dim-sm { color: #909399; font-size: 11px; font-weight: normal; }
.color-dot-sm { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; vertical-align: middle; }
.ops { display: flex; gap: 6px; flex-wrap: wrap; }

.shift-cards { margin-top: 6px; display: flex; flex-direction: column; gap: 8px; }
.seq-caption { margin-top: 12px; font-size: 12px; color: #606266; font-weight: 500; }
.shift-card { display: flex; align-items: center; gap: 12px; background: #fafbfc; border: 1px solid #ebeef5; border-radius: 6px; padding: 8px 12px; }
.shift-label { display: flex; align-items: center; gap: 6px; font-weight: 500; width: 180px; flex: none; }
.color-dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
.seq-flow { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.seq-node { display: inline-flex; align-items: center; gap: 2px; font-size: 13px; }
.seq-node .name-chip { background: #ecf5ff; color: #409eff; padding: 2px 6px; border-radius: 4px; font-weight: 500; }
.seq-node.filled .name-chip { background: #f0f9eb; color: #67c23a; }
.arrow { color: #c0c4cc; margin: 0 4px; }

.shift-edit-list { display: flex; flex-direction: column; gap: 10px; max-height: 52vh; overflow-y: auto; }
.shift-edit-card { border: 1px solid #ebeef5; border-radius: 6px; padding: 12px; }
.shift-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.groups-wrap { display: flex; flex-direction: column; gap: 6px; }
.group-row { display: flex; align-items: center; gap: 8px; padding: 4px 8px; border: 1px solid transparent; border-radius: 6px; cursor: pointer; }
.group-row:hover { background: #f5f9ff; }
.group-row.is-start { border-color: var(--el-color-success); background: #f0f9eb; }
.group-label { min-width: 84px; color: #606266; font-size: 13px; flex: none; display: flex; align-items: center; gap: 4px; }
.start-badge { transform: scale(0.88); transform-origin: left center; }
.start-hint { font-size: 12px; color: #909399; margin-bottom: 4px; }
.person-inputs { display: flex; gap: 6px; flex-wrap: wrap; }
.add-group { align-self: flex-start; }

.dialog-tabs { margin-bottom: 0; }
.dialog-tabs :deep(.el-tabs__content) { padding: 10px 2px; max-height: 68vh; overflow-y: auto; }

.preview-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; padding: 8px 12px; background: #fafbfc; border-radius: 4px; border: 1px solid #ebeef5; }
.preview-scroll { max-height: 56vh; overflow-y: auto; border: 1px solid #ebeef5; border-radius: 6px; }
.preview-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.preview-table th, .preview-table td { border-bottom: 1px solid #ebeef5; padding: 6px 8px; text-align: center; }
.preview-table thead th { background: #fafbfc; font-weight: 500; white-space: nowrap; font-size: 12px; color: #606266; }
.date-col { width: 84px; }
.date-cell { line-height: 1.4; }
.date-str { font-weight: 500; color: #303133; font-size: 12px; }
.week-str { font-size: 11px; color: #909399; }
.week-str.weekend { color: #e6a23c; }
.name-cell { text-align: center; }
.name-chip-sm { display: inline-block; margin: 1px 2px; background: #ecf5ff; color: #409eff; padding: 1px 6px; border-radius: 4px; font-size: 12px; font-weight: 500; line-height: 1.5; }
.name-chip-sm.chip-warn { background: #fef0f0; color: #f56c6c; }
.preview-table td.cell-warn, .preview-table td.date-warn { background: #fef0f0; }
.warn-legend { font-size: 12px; color: #f56c6c; margin-left: 12px; }
.preview-empty { padding: 20px; text-align: center; color: #c0c4cc; font-size: 13px; }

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
