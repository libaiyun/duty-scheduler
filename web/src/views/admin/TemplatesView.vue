<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut, ShiftOut, TemplateOut } from '@/api/types'

type GridRow = { day_index: number; shift_def_id: number; slot_index: number; person_id: number | null }

const templates = ref<TemplateOut[]>([])
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])

const dialog = ref(false)
const mode = ref<'create' | 'copy'>('create')
const sourceLabel = ref('')
const cycleDays = ref(3)
const effectiveFrom = ref(dayjs().format('YYYY-MM-DD'))
const grid = ref<GridRow[]>([])
const orders = ref<Record<number, number[]>>({})

const shiftMap = computed<Record<number, ShiftOut>>(() =>
  Object.fromEntries(shifts.value.map((s) => [s.id, s])),
)
const personMap = computed<Record<number, string>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p.name])),
)

const activeShifts = computed(() =>
  shifts.value
    .filter((s) => s.status === 'active')
    .sort((a, b) => (a.start_time < b.start_time ? -1 : 1)),
)

const latestId = computed<number | null>(() => {
  const candidates = templates.value.filter((t) => t.status === 'active').sort((a, b) => b.version - a.version)
  return candidates[0]?.id ?? null
})

const days = computed(() => Array.from({ length: cycleDays.value }, (_, i) => i + 1))

function fmtTime(s: ShiftOut): string {
  return `${s.start_time.slice(0, 5)}-${s.end_time <= s.start_time ? '次日' : ''}${s.end_time.slice(0, 5)}`
}

/** 某天某班次的岗位行，按岗位序号排序 */
function cell(day: number, shiftId: number): GridRow[] {
  return grid.value
    .filter((r) => r.day_index === day && r.shift_def_id === shiftId)
    .sort((a, b) => a.slot_index - b.slot_index)
}

function grouped(t: TemplateOut) {
  const byDay = new Map<number, Map<number, number[]>>()
  for (const s of t.slots) {
    if (!byDay.has(s.day_index)) byDay.set(s.day_index, new Map())
    const byShift = byDay.get(s.day_index)!
    if (!byShift.has(s.shift_def_id)) byShift.set(s.shift_def_id, [])
    byShift.get(s.shift_def_id)!.push(s.person_id)
  }
  return [...byDay.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([day, byShift]) => ({
      day,
      items: [...byShift.entries()]
        .sort((a, b) => {
          const sa = shiftMap.value[a[0]]?.start_time ?? ''
          const sb = shiftMap.value[b[0]]?.start_time ?? ''
          return sa < sb ? -1 : 1
        })
        .map(([shiftId, pids]) => ({
          shiftName: shiftMap.value[shiftId]?.name ?? `班次${shiftId}`,
          time: shiftMap.value[shiftId] ? fmtTime(shiftMap.value[shiftId]) : '',
          names: pids.map((id) => personMap.value[id] ?? `人员${id}`),
        })),
    }))
}

async function load(): Promise<void> {
  const [tpls, sh, ps] = await Promise.all([api.templates(), api.shifts(), api.persons()])
  templates.value = tpls
  shifts.value = sh
  persons.value = ps.filter((p) => p.status === 'active' && p.role !== 'admin')
}

function buildGrid(dayCount: number, copied?: TemplateOut): { rows: GridRow[]; dropped: number } {
  const usable = activeShifts.value
  const rows: GridRow[] = []
  for (let d = 1; d <= dayCount; d++) {
    for (const sh of usable) {
      for (let k = 0; k < sh.required_count; k++) {
        const prev = copied?.slots.find(
          (x) => x.day_index === d && x.shift_def_id === sh.id && x.slot_index === k,
        )
        rows.push({ day_index: d, shift_def_id: sh.id, slot_index: k, person_id: prev?.person_id ?? null })
      }
    }
  }
  let dropped = 0
  if (copied) {
    dropped = copied.slots.filter((s) => !usable.some((u) => u.id === s.shift_def_id)).length
  }
  return { rows, dropped }
}

/** 从已有模板推断每个班次的人员顺序（按天、岗位出现顺序去重） */
function ordersFromTemplate(t: TemplateOut): Record<number, number[]> {
  const res: Record<number, number[]> = {}
  for (const sh of activeShifts.value) {
    const seq: number[] = []
    for (let d = 1; d <= t.cycle_days; d++) {
      const slots = t.slots
        .filter((s) => s.day_index === d && s.shift_def_id === sh.id)
        .sort((a, b) => a.slot_index - b.slot_index)
      for (const s of slots) {
        if (!seq.includes(s.person_id)) seq.push(s.person_id)
      }
    }
    res[sh.id] = seq
  }
  return res
}

function resetOrders(): void {
  const o: Record<number, number[]> = {}
  for (const sh of activeShifts.value) o[sh.id] = []
  orders.value = o
}

function openCreate(): void {
  mode.value = 'create'
  sourceLabel.value = ''
  cycleDays.value = 3
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  grid.value = buildGrid(3).rows
  resetOrders()
  dialog.value = true
}

function openCopy(t: TemplateOut): void {
  mode.value = 'copy'
  sourceLabel.value = `基于 v${t.version}`
  cycleDays.value = t.cycle_days
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  const { rows, dropped } = buildGrid(t.cycle_days, t)
  grid.value = rows
  orders.value = ordersFromTemplate(t)
  dialog.value = true
  if (dropped) {
    ElMessage.warning(`原版本中有 ${dropped} 个岗位引用了已停用班次，已从新版本中移除`)
  }
}

watch(cycleDays, (d) => {
  if (!dialog.value) return
  const prev = grid.value
  grid.value = buildGrid(d).rows.map((r) => {
    const old = prev.find(
      (p) => p.day_index === r.day_index && p.shift_def_id === r.shift_def_id && p.slot_index === r.slot_index,
    )
    return { ...r, person_id: old?.person_id ?? null }
  })
})

/** 按班次分别轮转：每个班次用它自己的人员顺序，逐天取 required_count 人 */
function rotateFill(): void {
  const missing = activeShifts.value.find((sh) => (orders.value[sh.id] ?? []).length < sh.required_count)
  if (missing) {
    ElMessage.warning(
      `请为「${missing.name}」设置至少 ${missing.required_count} 个人员顺序（当前 ${
        (orders.value[missing.id] ?? []).length
      } 个）`,
    )
    return
  }
  for (const sh of activeShifts.value) {
    const seq = orders.value[sh.id] ?? []
    const n = sh.required_count
    for (let d = 1; d <= cycleDays.value; d++) {
      const start = ((d - 1) * n) % seq.length
      for (let k = 0; k < n; k++) {
        const row = grid.value.find(
          (r) => r.day_index === d && r.shift_def_id === sh.id && r.slot_index === k,
        )
        if (row) row.person_id = seq[(start + k) % seq.length]
      }
    }
  }
  ElMessage.success('已按各班次人员顺序轮转填充')
}

function copyFirstDay(): void {
  for (let d = 2; d <= cycleDays.value; d++) {
    for (const r of grid.value.filter((x) => x.day_index === d)) {
      const src = grid.value.find(
        (x) => x.day_index === 1 && x.shift_def_id === r.shift_def_id && x.slot_index === r.slot_index,
      )
      if (src) r.person_id = src.person_id
    }
  }
  ElMessage.success('已将第 1 天配置复制到全部天数')
}

function clearAll(): void {
  for (const r of grid.value) r.person_id = null
  ElMessage.success('已清空')
}

function submit(): void {
  if (!grid.value.length) {
    ElMessage.warning('当前没有可用的启用班次，请先在「班次配置」中启用班次')
    return
  }
  const missing = grid.value.find((r) => !r.person_id)
  if (missing) {
    const sh = shiftMap.value[missing.shift_def_id]
    ElMessage.warning(
      `请为所有岗位选择人员：第 ${missing.day_index} 天 ${sh?.name ?? ''}${
        sh && sh.required_count > 1 ? ` 岗位${missing.slot_index + 1}` : ''
      }`,
    )
    return
  }
  ElMessageBox.confirm(
    `将创建 v${(templates.value[0]?.version ?? 0) + 1} 版本（${cycleDays.value} 天循环，${grid.value.length} 个岗位，生效日 ${effectiveFrom.value}）。创建后需点击「按此模板重排」才会更新排班日历。`,
    '确认创建',
    { confirmButtonText: '创建', cancelButtonText: '取消' },
  )
    .then(async () => {
      await api.createTemplate({
        cycle_days: cycleDays.value,
        effective_from: effectiveFrom.value,
        slots: grid.value.map(({ day_index, shift_def_id, person_id, slot_index }) => ({
          day_index,
          shift_def_id,
          person_id,
          slot_index,
        })),
      })
      ElMessage.success('新版本已创建，点击「按此模板重排」即可生效')
      dialog.value = false
      await load()
    })
    .catch(() => undefined)
}

async function apply(t: TemplateOut): Promise<void> {
  const res = await api.applyTemplate(t.id)
  if (res.conflict_count > 0) {
    ElMessage.warning(`重排完成，但有 ${res.conflict_count} 个班次与请假/换班等冲突被跳过，请到排班日历核对`)
  } else {
    ElMessage.success(`已按 v${t.version} 重排未来 90 天排班，无冲突`)
  }
}

async function disable(t: TemplateOut): Promise<void> {
  await api.disableTemplate(t.id)
  ElMessage.success(`已停用 v${t.version}`)
  await load()
}

async function enable(t: TemplateOut): Promise<void> {
  await api.enableTemplate(t.id)
  ElMessage.success(`已启用 v${t.version}`)
  await load()
}

async function remove(t: TemplateOut): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除 v${t.version} 吗？已生成排班的模板无法删除（可改为停用）。`,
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
  } catch {
    // 409 等错误由拦截器统一提示
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>排班模板</h3>
      <el-button type="primary" @click="openCreate">新建版本</el-button>
    </div>

    <el-empty v-if="!templates.length" description="暂无模板，点击右上角新建版本" />

    <el-card v-for="t in templates" :key="t.id" class="tpl">
      <div class="head">
        <div class="meta">
          <span class="ver">v{{ t.version }}</span>
          <el-tag v-if="t.id === latestId" size="small" effect="dark">最新版本</el-tag>
          <el-tag :type="t.status === 'active' ? 'success' : 'info'" size="small">
            {{ t.status === 'active' ? '启用中' : '已停用' }}
          </el-tag>
          <span class="dim">{{ t.cycle_days }} 天循环 · 生效 {{ t.effective_from }}</span>
        </div>
        <div class="ops">
          <el-button v-if="t.status === 'active'" size="small" type="primary" @click="apply(t)">按此模板重排</el-button>
          <el-button size="small" @click="openCopy(t)">另存为新版本</el-button>
          <el-button v-if="t.status === 'active'" size="small" type="warning" @click="disable(t)">停用</el-button>
          <el-button v-else size="small" type="success" @click="enable(t)">启用</el-button>
          <el-button size="small" type="danger" @click="remove(t)">删除</el-button>
        </div>
      </div>

      <div class="grid">
        <div v-for="d in grouped(t)" :key="d.day" class="day-row">
          <span class="day-label">第{{ d.day }}天</span>
          <span v-for="(it, i) in d.items" :key="i" class="shift-chip">
            <em>{{ it.shiftName }}</em>
            <span class="time">{{ it.time }}</span>
            <strong>{{ it.names.join('、') }}</strong>
          </span>
        </div>
      </div>
    </el-card>

    <el-dialog
      v-model="dialog"
      :title="mode === 'create' ? '新建模板版本' : `另存为新版本${sourceLabel ? ' · ' + sourceLabel : ''}`"
      width="820px"
      top="4vh"
    >
      <el-form label-width="90px" inline>
        <el-form-item label="循环天数">
          <el-input-number v-model="cycleDays" :min="1" :max="60" />
        </el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
      </el-form>

      <div class="rotate-box">
        <div class="rotate-title">
          轮转填充
          <span class="dim">为每个班次选定人员顺序，按天轮流值班（第 1 天取前 N 人，第 2 天顺延）</span>
        </div>
        <div v-for="sh in activeShifts" :key="sh.id" class="rotate-row">
          <span class="rotate-shift">{{ sh.name }}<span class="dim">（每班 {{ sh.required_count }} 人）</span></span>
          <el-select
            v-model="orders[sh.id]"
            multiple
            collapse-tags
            collapse-tags-tooltip
            size="small"
            placeholder="按顺序选择人员"
            style="flex: 1"
          >
            <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </div>
        <div class="rotate-actions">
          <el-button size="small" type="primary" plain @click="rotateFill">按班次轮转填充</el-button>
          <el-button size="small" @click="copyFirstDay">第 1 天复制到全部</el-button>
          <el-button size="small" @click="clearAll">清空</el-button>
        </div>
      </div>

      <el-table :data="days" size="small" max-height="62vh" border>
        <el-table-column label="天" width="64" fixed>
          <template #default="{ row: day }">
            <span class="day-cell">第{{ day }}天</span>
          </template>
        </el-table-column>
        <el-table-column v-for="sh in activeShifts" :key="sh.id" :label="`${sh.name} ${fmtTime(sh)}`" min-width="240">
          <template #default="{ row: day }">
            <div class="cell">
              <el-select
                v-for="r in cell(day, sh.id)"
                :key="r.slot_index"
                v-model="r.person_id"
                size="small"
                placeholder="请选择"
                style="width: 100%"
              >
                <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
              </el-select>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.tpl { margin-bottom: 12px; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ver { font-weight: 600; font-size: 15px; }
.dim { color: #909399; font-size: 12px; font-weight: 400; }
.ops { display: flex; gap: 6px; flex-wrap: wrap; }
.grid { margin-top: 12px; }
.day-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 6px 0; border-top: 1px dashed #ebeef5; }
.day-row:first-child { border-top: none; }
.day-label { width: 64px; color: #606266; font-size: 13px; flex: none; }
.shift-chip {
  display: inline-flex; align-items: center; gap: 6px;
  background: #f5f7fa; border: 1px solid #ebeef5; border-radius: 6px;
  padding: 4px 10px; font-size: 13px;
}
.shift-chip em { font-style: normal; color: #409eff; font-weight: 500; }
.shift-chip .time { color: #909399; font-size: 12px; }
.shift-chip strong { color: #303133; font-weight: 500; }
.rotate-box { background: #fafafa; border: 1px solid #ebeef5; border-radius: 6px; padding: 10px 12px; margin-bottom: 12px; }
.rotate-title { font-size: 13px; color: #303133; font-weight: 500; display: flex; gap: 8px; align-items: baseline; margin-bottom: 8px; }
.rotate-row { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.rotate-shift { width: 120px; font-size: 13px; color: #606266; flex: none; }
.rotate-actions { display: flex; gap: 8px; margin-top: 8px; }
.day-cell { color: #606266; font-size: 13px; }
.cell { display: flex; flex-direction: row; gap: 4px; }
</style>
