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

const shiftMap = computed<Record<number, ShiftOut>>(() =>
  Object.fromEntries(shifts.value.map((s) => [s.id, s])),
)
const personMap = computed<Record<number, string>>(() =>
  Object.fromEntries(persons.value.map((p) => [p.id, p.name])),
)

/** 最新版本（版本号最大的启用模板）；注意：是否已用于生成排班需点击「按此模板重排」 */
const latestId = computed<number | null>(() => {
  const candidates = templates.value.filter((t) => t.status === 'active').sort((a, b) => b.version - a.version)
  return candidates[0]?.id ?? null
})

function fmtTime(s: ShiftOut): string {
  return `${s.start_time.slice(0, 5)}-${s.end_time <= s.start_time ? '次日' : ''}${s.end_time.slice(0, 5)}`
}

/** 把模板槽位按「天 → 班次 → 人员」聚合成可读结构 */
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

/** 按「循环天数 × 启用班次 × 每班人数」铺网格；copied 用于另存时保留原人员 */
function buildGrid(days: number, copied?: TemplateOut): { rows: GridRow[]; dropped: number } {
  const usable = shifts.value
    .filter((s) => s.status === 'active')
    .sort((a, b) => (a.start_time < b.start_time ? -1 : 1))
  const rows: GridRow[] = []
  for (let d = 1; d <= days; d++) {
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

function openCreate(): void {
  mode.value = 'create'
  sourceLabel.value = ''
  cycleDays.value = 3
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  grid.value = buildGrid(3).rows
  dialog.value = true
}

function openCopy(t: TemplateOut): void {
  mode.value = 'copy'
  sourceLabel.value = `基于 v${t.version}`
  cycleDays.value = t.cycle_days
  effectiveFrom.value = dayjs().format('YYYY-MM-DD')
  const { rows, dropped } = buildGrid(t.cycle_days, t)
  grid.value = rows
  dialog.value = true
  if (dropped) {
    ElMessage.warning(`原版本中有 ${dropped} 个岗位引用了已停用班次，已从新版本中移除`)
  }
}

watch(cycleDays, (days) => {
  if (!dialog.value) return
  const prev = grid.value
  const { rows } = buildGrid(days)
  grid.value = rows.map((r) => {
    const old = prev.find(
      (p) => p.day_index === r.day_index && p.shift_def_id === r.shift_def_id && p.slot_index === r.slot_index,
    )
    return { ...r, person_id: old?.person_id ?? null }
  })
})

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
    `将创建 v${(templates.value[0]?.version ?? 0) + 1} 版本（${cycleDays.value} 天循环，生效日 ${effectiveFrom.value}）。创建后需点击「按此模板重排」才会更新排班日历。`,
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
      width="720px"
      top="6vh"
    >
      <el-form label-width="90px" inline>
        <el-form-item label="循环天数">
          <el-input-number v-model="cycleDays" :min="1" :max="60" />
        </el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
      </el-form>
      <div class="hint">
        已按「循环天数 × 启用班次」自动铺好 {{ grid.length }} 个岗位，只需为每个岗位选择人员。
      </div>
      <el-table :data="grid" size="small" max-height="420">
        <el-table-column label="第几天" width="80">
          <template #default="{ row }">第{{ row.day_index }}天</template>
        </el-table-column>
        <el-table-column label="班次" width="200">
          <template #default="{ row }">
            <span>{{ shiftMap[row.shift_def_id]?.name }}</span>
            <span class="dim" style="margin-left: 6px">{{ shiftMap[row.shift_def_id] ? fmtTime(shiftMap[row.shift_def_id]) : '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="岗位" width="70">
          <template #default="{ row }">
            <span v-if="(shiftMap[row.shift_def_id]?.required_count ?? 1) > 1">{{ row.slot_index + 1 }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
        <el-table-column label="值班人员">
          <template #default="{ row }">
            <el-select v-model="row.person_id" size="small" placeholder="请选择人员" style="width: 100%">
              <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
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
.dim { color: #909399; font-size: 12px; }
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
.hint { color: #909399; font-size: 12px; margin: 4px 0 10px; }
</style>
