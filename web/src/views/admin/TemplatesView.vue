<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut, ShiftOut, TemplateOut } from '@/api/types'

/** UI 内部结构：每个班次一行，每组是一个人员数组 */
type Group = number[]  // person_id 数组，长度 = shift.required_count
type ShiftRow = { shift_def_id: number; groups: Group[] }

const templates = ref<TemplateOut[]>([])
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])

const dialog = ref(false)
const activeTab = ref<'config' | 'preview'>('config')
const mode = ref<'create' | 'copy' | 'edit'>('create')
const editingId = ref<number | null>(null)
const sourceLabel = ref('')
const nameInput = ref('')
const descInput = ref('')
const effectiveFrom = ref(dayjs().format('YYYY-MM-DD'))
const rows = ref<ShiftRow[]>([])

// 重排确认 dialog
const applyDialog = ref(false)
const applyTarget = ref<TemplateOut | null>(null)
const applyDays = ref(90)
const applyPreview = ref<{ actual_start: string; end_date: string; skipped_past_days: number; coverage_count: number; conflict_count: number; conflict_days: number; preset_effective_from: string } | null>(null)
const applyLoading = ref(false)
const DAYS_OPTIONS = [30, 90, 180, 365]

const shiftMap = computed<Record<number, ShiftOut>>(() =>
  Object.fromEntries(shifts.value.map((s) => [s.id, s])),
)
const personMap = computed<Record<number, string>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p.name])),
)

/** 系统自动计算的 LCM */
const cycleDays = computed<number>(() => {
  const gcd = (a: number, b: number): number => (b === 0 ? a : gcd(b, a % b))
  const lcm = (a: number, b: number): number => (a * b) / gcd(a, b)
  if (!rows.value.length) return 0
  const lens = rows.value.map((r) => Math.max(1, r.groups.length))
  let acc = lens[0]
  for (const l of lens.slice(1)) acc = lcm(acc, l)
  return acc
})

/** 预览：LCM 天展开后的 [ { date, weekday, shifts: [ [names...], ... ] } ] */
const weekCN = ['日', '一', '二', '三', '四', '五', '六']
const previewRows = computed(() => {
  if (!rows.value.length || !cycleDays.value || !effectiveFrom.value) return []
  const start = dayjs(effectiveFrom.value)
  const out: { date: string; weekday: string; cells: string[][] }[] = []
  for (let d = 0; d < cycleDays.value; d++) {
    const date = start.add(d, 'day')
    const cells: string[][] = rows.value.map((r) => {
      const shiftLen = r.groups.length
      const seqIdx = shiftLen > 0 ? d % shiftLen : 0
      const grp = r.groups[seqIdx] ?? []
      return grp.map((pid) => personMap.value[pid] ?? '未选')
    })
    out.push({
      date: date.format('YYYY-MM-DD'),
      weekday: weekCN[date.day()],
      cells,
    })
  }
  return out
})

/** 班次的显示顺序（按开始时间） */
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

/** 把后端 TemplateOut 转成前端 rows */
function tplToRows(tpl: TemplateOut): ShiftRow[] {
  return tpl.shifts.map((s) => ({
    shift_def_id: s.shift_def_id,
    groups: s.groups.map((g) => [...g]),
  }))
}

async function load(): Promise<void> {
  const [tpls, sh, ps] = await Promise.all([api.templates(), api.shifts(), api.persons()])
  templates.value = tpls
  shifts.value = sh.filter((s) => s.status === 'active').sort((a, b) => (a.start_time < b.start_time ? -1 : 1))
  persons.value = ps.filter((p) => p.status === 'active' && p.role !== 'admin')
}

function openCreate(): void {
  mode.value = 'create'
  editingId.value = null
  sourceLabel.value = ''
  nameInput.value = ''
  descInput.value = ''
  activeTab.value = 'config'
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  rows.value = shifts.value.map((s) => ({
    shift_def_id: s.id,
    groups: [Array(s.required_count).fill(0)],  // 一组，每人占位 0
  }))
  dialog.value = true
}

function openCopy(t: TemplateOut): void {
  mode.value = 'copy'
  editingId.value = null
  sourceLabel.value = `基于「${t.name}」`
  nameInput.value = `${t.name} · 副本`
  descInput.value = t.description ?? ''
  activeTab.value = 'config'
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  const src = tplToRows(t)
  const srcMap = new Map(src.map((r) => [r.shift_def_id, r]))
  rows.value = shifts.value.map((s) => {
    const prev = srcMap.get(s.id)
    if (prev) return { shift_def_id: s.id, groups: prev.groups.map((g) => [...g]) }
    return { shift_def_id: s.id, groups: [Array(s.required_count).fill(0)] }
  })
  dialog.value = true
}

function openEdit(t: TemplateOut): void {
  mode.value = 'edit'
  editingId.value = t.id
  sourceLabel.value = ''
  nameInput.value = t.name
  descInput.value = t.description ?? ''
  activeTab.value = 'config'
  effectiveFrom.value = t.effective_from
  const src = tplToRows(t)
  const srcMap = new Map(src.map((r) => [r.shift_def_id, r]))
  rows.value = shifts.value.map((s) => {
    const prev = srcMap.get(s.id)
    if (prev) return { shift_def_id: s.id, groups: prev.groups.map((g) => [...g]) }
    return { shift_def_id: s.id, groups: [Array(s.required_count).fill(0)] }
  })
  dialog.value = true
}

function addGroup(row: ShiftRow): void {
  const shift = shiftMap.value[row.shift_def_id]
  if (!shift) return
  row.groups.push(Array(shift.required_count).fill(0))
}

function removeGroup(row: ShiftRow, idx: number): void {
  row.groups.splice(idx, 1)
  if (row.groups.length === 0) {
    // 至少保留一组
    const shift = shiftMap.value[row.shift_def_id]
    if (shift) row.groups.push(Array(shift.required_count).fill(0))
  }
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

async function submit(): Promise<void> {
  if (!nameInput.value.trim()) {
    ElMessage.warning('请填写模板名称')
    return
  }
  const missing = allFilled()
  if (missing) {
    ElMessage.warning(missing)
    return
  }
  const shiftsPayload = rows.value.map((r) => ({
    shift_def_id: r.shift_def_id,
    sequence: r.groups.map((g) => ({ persons: g })),
  }))

  try {
    if (mode.value === 'edit' && editingId.value !== null) {
      await api.patchTemplate(editingId.value, {
        name: nameInput.value.trim(),
        description: descInput.value.trim() || null,
        effective_from: effectiveFrom.value,
        shifts: shiftsPayload,
      })
      ElMessage.success('模板已更新')
    } else {
      await api.createTemplate({
        name: nameInput.value.trim(),
        description: descInput.value.trim() || null,
        effective_from: effectiveFrom.value,
        shifts: shiftsPayload,
      })
      ElMessage.success('模板已创建')
    }
  } catch {
    return
  }
  dialog.value = false
  await load()
}

async function apply(t: TemplateOut): Promise<void> {
  applyTarget.value = t
  applyDays.value = 90
  applyDialog.value = true
  await refreshApplyPreview()
}

async function refreshApplyPreview(): Promise<void> {
  if (!applyTarget.value) return
  applyPreview.value = await api.applyTemplatePreview(applyTarget.value.id, applyDays.value)
}

async function confirmApply(): Promise<void> {
  if (!applyTarget.value) return
  applyLoading.value = true
  try {
    const res = await api.applyTemplate(applyTarget.value.id, applyDays.value)
    const note = res.actual_start !== applyTarget.value.effective_from
      ? `（实际从 ${res.actual_start} 开始，跳过已过日期）`
      : ''
    if (res.conflict_count > 0) {
      ElMessage.warning(`重排完成：${res.conflict_count} 个班次冲突被跳过${note}`)
    } else {
      ElMessage.success(`已应用「${applyTarget.value.name}」重排 ${applyDays.value} 天排班${note}`)
    }
    applyDialog.value = false
    await load()
  } finally {
    applyLoading.value = false
  }
}

async function remove(t: TemplateOut): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除模板「${t.name}」吗？此操作不可恢复。已排好的班次不会受到影响。`,
      '删除模板',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await api.deleteTemplate(t.id)
    ElMessage.success('已删除')
    await load()
  } catch {}
}

/** 后端版本展示用：把 groups 展平成可读序列 */
function readableSequence(t: TemplateOut): string {
  return t.shifts
    .map((s) => {
      const sh = shiftMap.value[s.shift_def_id]
      const names = s.groups.map((g) => g.map((p) => personMap.value[p] ?? `#${p}`).join('/'))
      return `${sh?.name ?? `班次${s.shift_def_id}`}(${s.cycle_length}): ${names.join(' → ')}`
    })
    .join('；')
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>排班模板</h3>
      <el-button type="primary" @click="openCreate">新建模板</el-button>
    </div>

    <el-empty v-if="!templates.length" description="暂无模板，点击右上角新建" />

    <el-card v-for="t in templates" :key="t.id" class="tpl">
      <div class="head">
        <div class="meta">
          <span class="preset-name">{{ t.name }}</span>
          <span class="dim">循环周期 {{ t.cycle_days }} 天 · 生效 {{ t.effective_from }}</span>
        </div>
        <div class="ops">
          <el-button size="small" type="primary" @click="apply(t)">重排应用</el-button>
          <el-button size="small" @click="openEdit(t)">编辑</el-button>
          <el-button size="small" @click="openCopy(t)">复制</el-button>
          <el-button size="small" type="danger" @click="remove(t)">删除</el-button>
        </div>
      </div>

      <!-- 只读展示：每个班次的序列 -->
      <div class="shift-cards">
        <div v-for="s in t.shifts" :key="s.shift_def_id" class="shift-card">
          <div class="shift-label">
            <span class="color-dot" :style="{ background: shiftMap[s.shift_def_id]?.color ?? '#409eff' }" />
            {{ shiftMap[s.shift_def_id]?.name ?? `班次${s.shift_def_id}` }}
            <span class="dim">({{ fmtTime(shiftMap[s.shift_def_id]) }} · {{ s.cycle_length }}组循环)</span>
          </div>
          <div class="seq-flow">
            <span
              v-for="(g, gi) in s.groups"
              :key="gi"
              class="seq-node"
              :class="{ filled: groupFilled(g) }"
            >
              <span v-for="(pid, pi) in g" :key="pi" class="name-chip">
                {{ personName(pid) }}
                <span v-if="pi < g.length - 1">/</span>
              </span>
              <span v-if="gi < s.groups.length - 1" class="arrow">→</span>
            </span>
          </div>
        </div>
      </div>
    </el-card>

    <!-- 新建 / 复制 对话框 -->
    <el-dialog
      v-model="dialog"
      :title="mode === 'create' ? '新建模板' : mode === 'edit' ? '编辑模板' : `复制模板 ${sourceLabel ? '· ' + sourceLabel : ''}`"
      width="960px"
      top="3vh"
    >
      <el-tabs v-model="activeTab" class="dialog-tabs">
        <el-tab-pane label="序列配置" name="config">
          <el-form label-width="90px" inline>
            <el-form-item label="模板名称" required>
              <el-input v-model="nameInput" placeholder="如：常规排班、春节模式" maxlength="80" style="width:220px" />
            </el-form-item>
            <el-form-item label="描述">
              <el-input v-model="descInput" placeholder="可选说明" maxlength="200" style="width:220px" />
            </el-form-item>
          </el-form>
          <el-form label-width="90px" inline>
            <el-form-item label="生效日期">
              <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
            </el-form-item>
            <el-form-item label="循环周期">
              <el-tag type="info" effect="plain">LCM {{ cycleDays || '自动计算' }} 天</el-tag>
              <span class="dim" style="margin-left: 8px">（系统自动计算）</span>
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
                <div v-for="(group, gi) in r.groups" :key="gi" class="group-row">
                  <span class="group-label">第 {{ gi + 1 }} 组</span>
                  <div class="person-inputs">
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
                  <el-button v-if="r.groups.length > 1" text type="danger" size="small" @click="removeGroup(r, gi)">删</el-button>
                </div>
                <el-button class="add-group" text type="primary" size="small" @click="addGroup(r)">+ 加一组</el-button>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane :label="`展开预览 · LCM ${cycleDays || 0} 天`" name="preview">
          <div class="preview-head">
            <span class="dim">基于生效日期 {{ effectiveFrom }} 推算，完整循环一次共 {{ cycleDays || 0 }} 天</span>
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
                  <td class="date-cell">
                    <div class="date-str">{{ row.date.slice(5) }}</div>
                    <div class="week-str" :class="{ weekend: row.weekday === '六' || row.weekday === '日' }">
                      周{{ row.weekday }}
                    </div>
                  </td>
                  <td v-for="(names, si) in row.cells" :key="si" class="name-cell">
                    <span v-for="(n, ni) in names" :key="ni" class="name-chip-sm">{{ n }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-if="!previewRows.length" class="preview-empty">请先完整填写每个班次的人员</div>
          </div>
        </el-tab-pane>
      </el-tabs>

      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button v-if="activeTab === 'config'" type="success" plain @click="activeTab = 'preview'">预览展开 →</el-button>
        <el-button type="primary" @click="submit">创建</el-button>
      </template>
    </el-dialog>

    <!-- 重排确认对话框 -->
    <el-dialog v-model="applyDialog" title="重排确认" width="520px" @open="refreshApplyPreview">
      <div v-if="applyPreview" style="font-size:14px">
        <div style="font-weight:600;margin-bottom:8px">
          即将应用模板 <b>「{{ applyTarget?.name }}」</b> 并覆盖未来排班
        </div>

        <el-form label-width="90px" inline style="margin:12px 0">
          <el-form-item label="排未来">
            <el-radio-group v-model="applyDays" @change="refreshApplyPreview">
              <el-radio v-for="d in DAYS_OPTIONS" :key="d" :value="d">{{ d }} 天</el-radio>
            </el-radio-group>
          </el-form-item>
        </el-form>

        <table style="margin:8px 0;font-size:13px;line-height:1.9;width:100%">
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">模板生效</td><td><b>{{ applyPreview.preset_effective_from }}</b><span v-if="applyPreview.skipped_past_days > 0" style="color:#909399;font-size:12px;margin-left:8px">（跳过已过 {{ applyPreview.skipped_past_days }} 天）</span></td></tr>
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">实际展开</td><td>{{ applyPreview.actual_start }} → <b>{{ applyPreview.end_date }}</b>（{{ applyDays }} 天）</td></tr>
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">排班条目</td><td>约 <b>{{ applyPreview.coverage_count }}</b> 条</td></tr>
          <tr><td style="color:#909399;padding-right:12px;white-space:nowrap">冲突提示</td><td>
            <span v-if="applyPreview.conflict_count > 0" style="color:#e6a23c">⚠️ {{ applyPreview.conflict_count }} 个班次（跨 {{ applyPreview.conflict_days }} 天）有请假/换班/代班冲突，将保留原排班不覆盖</span>
            <span v-else style="color:#67c23a">✅ 无冲突</span>
          </td></tr>
        </table>
        <p style="color:#909399;font-size:12px;margin:0">确认后将覆盖未来 {{ applyDays }} 天排班。模板本身不会改变。</p>
      </div>
      <div v-else style="text-align:center;color:#909399;padding:24px 0">加载预览中...</div>
      <template #footer>
        <el-button @click="applyDialog = false">取消</el-button>
        <el-button type="primary" :loading="applyLoading" @click="confirmApply">确认重排</el-button>
      </template>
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

.shift-cards { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.shift-card {
  display: flex; align-items: center; gap: 12px;
  background: #fafbfc; border: 1px solid #ebeef5; border-radius: 6px;
  padding: 8px 12px;
}
.shift-label {
  display: flex; align-items: center; gap: 6px;
  font-weight: 500; width: 140px; flex: none;
}
.color-dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
.seq-flow { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.seq-node { display: inline-flex; align-items: center; gap: 2px; font-size: 13px; }
.seq-node .name-chip {
  background: #ecf5ff; color: #409eff; padding: 2px 6px; border-radius: 4px; font-weight: 500;
}
.seq-node.filled .name-chip { background: #f0f9eb; color: #67c23a; }
.arrow { color: #c0c4cc; margin: 0 4px; }

/* 编辑对话框 */
.shift-edit-list { display: flex; flex-direction: column; gap: 10px; max-height: 52vh; overflow-y: auto; }
.shift-edit-card {
  border: 1px solid #ebeef5; border-radius: 6px; padding: 12px;
}
.shift-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.groups-wrap { display: flex; flex-direction: column; gap: 6px; }
.group-row { display: flex; align-items: center; gap: 8px; }
.group-label { width: 50px; color: #606266; font-size: 13px; flex: none; }
.person-inputs { display: flex; gap: 6px; flex-wrap: wrap; }
.add-group { align-self: flex-start; }

/* Tabs */
.dialog-tabs { margin-bottom: 0; }
.dialog-tabs :deep(.el-tabs__content) { padding: 10px 2px; max-height: 68vh; overflow-y: auto; }

/* 预览区 */
.preview-head {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;
  padding: 8px 12px; background: #fafbfc; border-radius: 4px; border: 1px solid #ebeef5;
}
.preview-scroll { max-height: 56vh; overflow-y: auto; border: 1px solid #ebeef5; border-radius: 6px; }
.preview-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.preview-table th, .preview-table td { border-bottom: 1px solid #ebeef5; padding: 6px 8px; text-align: center; }
.preview-table thead th {
  background: #fafbfc; font-weight: 500;
  white-space: nowrap; font-size: 12px; color: #606266;
}
.date-col { width: 84px; }
.date-cell { line-height: 1.4; }
.date-str { font-weight: 500; color: #303133; font-size: 12px; }
.week-str { font-size: 11px; color: #909399; }
.week-str.weekend { color: #e6a23c; }
.name-cell { text-align: center; }
.name-chip-sm {
  display: inline-block; margin: 1px 2px;
  background: #ecf5ff; color: #409eff; padding: 1px 6px; border-radius: 4px;
  font-size: 12px; font-weight: 500; line-height: 1.5;
}
.preview-empty { padding: 20px; text-align: center; color: #c0c4cc; font-size: 13px; }
</style>
