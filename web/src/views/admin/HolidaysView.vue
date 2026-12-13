<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import { api } from '@/api/endpoints'

type HolidayRow = { id: number; holiday_date: string; name: string; type: string }

const thisYear = new Date().getFullYear()
const years = [thisYear - 1, thisYear, thisYear + 1, thisYear + 2]
const year = ref(thisYear)
const rows = ref<HolidayRow[]>([])
const loading = ref(false)

const dialog = ref(false)
const source = ref<'builtin' | 'url' | 'file'>('builtin')
const url = ref('')
const fileName = ref('')
const fileContent = ref('')
const syncing = ref(false)
const DEFAULT_URL = 'https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json'
const SOURCE_LABEL: Record<string, string> = { remote: '官方远程', builtin: '内置快照', url: '自定义地址', file: '上传文件' }

const WEEK = '日一二三四五六'
const summary = computed(() => ({
  holidays: rows.value.filter((r) => r.type === 'holiday').length,
  workdays: rows.value.filter((r) => r.type !== 'holiday').length,
}))

function weekday(value: string): string {
  return '周' + WEEK[new Date(`${value}T00:00:00`).getDay()]
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.holidays(year.value)
  } finally {
    loading.value = false
  }
}

function openDialog(): void {
  dialog.value = true
  if (!url.value) url.value = DEFAULT_URL
}

function onFile(file: { name?: string; raw?: File }): void {
  const raw = file?.raw
  if (!raw) return
  fileName.value = file.name || raw.name
  const reader = new FileReader()
  reader.onload = () => { fileContent.value = String(reader.result || '') }
  reader.readAsText(raw)
}

async function doSync(): Promise<void> {
  if (source.value === 'file' && !fileContent.value) {
    ElMessage.warning('请先选择 JSON 文件')
    return
  }
  syncing.value = true
  try {
    const result = await api.syncHolidays({
      source: source.value,
      year: year.value,
      url: source.value === 'url' ? url.value : undefined,
      content: source.value === 'file' ? fileContent.value : undefined,
    })
    ElMessage.success(`已同步 ${result.year} 年：节假日 ${result.holiday_days} 天、调休上班 ${result.workdays} 天（来源：${SOURCE_LABEL[result.source] || result.source}）`)
    dialog.value = false
    await load()
  } finally {
    syncing.value = false
  }
}

watch(year, load)
onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <div class="title-left">
        <h3>节假日</h3>
        <span class="dim">全局数据，按年整年覆盖</span>
      </div>
      <div class="ops">
        <el-select v-model="year" size="default" style="width: 110px">
          <el-option v-for="y in years" :key="y" :label="`${y} 年`" :value="y" />
        </el-select>
        <el-button type="primary" @click="openDialog">同步节假日</el-button>
      </div>
    </div>

    <el-alert class="tip" type="info" :closable="false" show-icon title="数据说明">
      <div class="tip-line">· 节假日为全局只读数据，不支持逐条增删改，只能按年同步覆盖。</div>
      <div class="tip-line">· 同步来源可选：官方节假日数据（内置快照 / 远程官方整理数据）、自定义地址、上传 JSON。</div>
      <div class="tip-line">· 「调休上班」会单独标记，供排班与考勤后续使用。</div>
    </el-alert>

    <el-card>
      <div class="summary">
        <span>共 <b>{{ rows.length }}</b> 天</span>
        <el-tag size="small" type="success">节假日 {{ summary.holidays }} 天</el-tag>
        <el-tag size="small" type="warning">调休上班 {{ summary.workdays }} 天</el-tag>
      </div>
      <el-table :data="rows" size="small" v-loading="loading" empty-text="该年份暂无数据，可点击「同步节假日」获取">
        <el-table-column prop="holiday_date" label="日期" width="130" />
        <el-table-column label="星期" width="80">
          <template #default="{ row }">{{ weekday(row.holiday_date) }}</template>
        </el-table-column>
        <el-table-column prop="name" label="名称" />
        <el-table-column label="类型" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="row.type === 'holiday' ? 'success' : 'warning'">
              {{ row.type === 'holiday' ? '节假日' : '调休上班' }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialog" title="同步节假日" width="520px">
      <el-form label-width="90px">
        <el-form-item label="目标年份">
          <b>{{ year }} 年</b>
          <span class="dim" style="margin-left: 8px">同步会覆盖该年份已有数据</span>
        </el-form-item>
        <el-form-item label="数据来源">
          <el-radio-group v-model="source">
            <el-radio value="builtin">官方节假日数据（推荐）</el-radio>
            <el-radio value="url">自定义地址</el-radio>
            <el-radio value="file">上传文件</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="source === 'builtin'" label=" ">
          <span class="dim">优先拉取官方整理数据（远程），不可用时回退内置快照</span>
        </el-form-item>
        <el-form-item v-if="source === 'url'" label="数据地址">
          <el-input v-model="url" placeholder="https://.../{year}.json" />
        </el-form-item>
        <el-form-item v-if="source === 'file'" label="JSON 文件">
          <el-upload
            drag
            :auto-upload="false"
            :limit="1"
            accept=".json,application/json"
            :on-change="onFile"
            :on-remove="() => { fileName = ''; fileContent = '' }"
          >
            <div class="upload-text">将 JSON 文件拖到此处，或点击选择</div>
            <div class="dim">结构：{ "year": 2026, "days": [{ "name": "元旦", "date": "2026-01-01", "isOffDay": true }] }</div>
          </el-upload>
          <div v-if="fileName" class="dim">已选择：{{ fileName }}</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="syncing" @click="doSync">开始同步</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.title-left { display: flex; align-items: center; gap: 10px; }
.title-left h3 { margin: 0; }
.ops { display: flex; gap: 8px; align-items: center; }
.dim { color: #909399; font-size: 12px; }
.tip { margin-bottom: 12px; }
.tip-line { font-size: 12px; line-height: 20px; }
.summary { display: flex; gap: 12px; align-items: center; margin-bottom: 10px; font-size: 13px; }
.upload-text { color: #606266; font-size: 13px; }
</style>
