<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { LeaveOption } from '@/api/types'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void
  (e: 'created'): void
}>()

const mode = ref<'week' | 'range'>('week')
const weekStart = ref(dayjs().startOf('week'))
const available = ref<LeaveOption[]>([])
const skipped = ref<LeaveOption[]>([])
const checked = ref<number[]>([])
const range = ref<[string, string] | null>(null)
const form = ref({ leave_type: '事假', reason: '' })
const loading = ref(false)

const weekLabel = computed(() => `${weekStart.value.format('MM-DD')} ~ ${weekStart.value.add(6, 'day').format('MM-DD')}`)

const leaveTypes = ['事假', '病假', '年假', '调休', '其他']

function visible(v: boolean): void {
  emit('update:modelValue', v)
}

async function loadWeek(): Promise<void> {
  const from = weekStart.value.format('YYYY-MM-DD')
  const to = weekStart.value.add(6, 'day').format('YYYY-MM-DD')
  const data = await api.leaveOptions(from, to)
  available.value = data.available
  skipped.value = data.skipped
  checked.value = data.available.map((o) => o.duty_shift_id)
}

async function prevWeek(): Promise<void> {
  weekStart.value = weekStart.value.subtract(7, 'day')
  await loadWeek()
}

async function nextWeek(): Promise<void> {
  weekStart.value = weekStart.value.add(7, 'day')
  await loadWeek()
}

async function selectRange(): Promise<void> {
  if (!range.value) return
  const data = await api.leaveOptions(range.value[0], range.value[1])
  available.value = data.available
  skipped.value = data.skipped
  checked.value = data.available.map((o) => o.duty_shift_id)
}

function selectAll(): void {
  checked.value = available.value.map((o) => o.duty_shift_id)
}

function clearAll(): void {
  checked.value = []
}

async function submit(): Promise<void> {
  if (!form.value.reason.trim()) {
    ElMessage.warning('请填写请假原因')
    return
  }
  loading.value = true
  try {
    if (mode.value === 'week') {
      if (!checked.value.length) {
        ElMessage.warning('请勾选至少一个班次')
        return
      }
      await api.createLeave({ leave_type: form.value.leave_type, reason: form.value.reason, shift_ids: checked.value })
    } else {
      if (!range.value) {
        ElMessage.warning('请选择日期范围')
        return
      }
      await api.createLeave({
        leave_type: form.value.leave_type, reason: form.value.reason,
        date_from: range.value[0], date_to: range.value[1],
      })
    }
    ElMessage.success('请假已提交，等待主任审批')
    visible(false)
    emit('created')
  } finally {
    loading.value = false
  }
}

watch(() => props.modelValue, async (open) => {
  if (open) {
    weekStart.value = dayjs().startOf('week')
    await loadWeek()
  }
})
</script>

<template>
  <el-dialog :model-value="modelValue" title="发起请假" width="640px" @update:model-value="visible">
    <el-form label-width="80px">
      <el-form-item label="请假类型">
        <el-select v-model="form.leave_type" style="width: 180px">
          <el-option v-for="t in leaveTypes" :key="t" :label="t" :value="t" />
        </el-select>
      </el-form-item>
      <el-form-item label="选择方式">
        <el-radio-group v-model="mode">
          <el-radio-button value="week">按周选班</el-radio-button>
          <el-radio-button value="range">按日期范围</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <template v-if="mode === 'week'">
        <el-form-item label="选择周">
          <div class="week-nav">
            <el-button size="small" @click="prevWeek">上一周</el-button>
            <span>{{ weekLabel }}</span>
            <el-button size="small" @click="nextWeek">下一周</el-button>
            <el-button size="small" @click="selectAll">全选</el-button>
            <el-button size="small" @click="clearAll">清空</el-button>
          </div>
        </el-form-item>
        <el-form-item label="本周班次">
          <el-checkbox-group v-model="checked" class="shift-grid">
            <el-checkbox v-for="o in available" :key="o.duty_shift_id" :value="o.duty_shift_id">
              {{ o.duty_date }} {{ o.shift_name }} {{ o.start_time }}-{{ o.end_time <= o.start_time ? '次日' : '' }}{{ o.end_time }}
            </el-checkbox>
          </el-checkbox-group>
          <div v-if="!available.length" class="hint">本周无可请假班次</div>
        </el-form-item>
        <el-form-item v-if="skipped.length" label="已跳过">
          <div v-for="s in skipped" :key="s.duty_shift_id" class="skip">
            {{ s.duty_date }} {{ s.shift_name }}：{{ s.reason }}
          </div>
        </el-form-item>
      </template>

      <template v-else>
        <el-form-item label="日期范围">
          <el-date-picker v-model="range" type="daterange" value-format="YYYY-MM-DD"
                          start-placeholder="开始日期" end-placeholder="结束日期" @change="selectRange" />
        </el-form-item>
        <el-form-item label="将请假">
          <div v-for="o in available" :key="o.duty_shift_id" class="hint">
            {{ o.duty_date }} {{ o.shift_name }} {{ o.start_time }}-{{ o.end_time }}
          </div>
          <div v-if="range && !available.length" class="hint">范围内无可请假班次</div>
          <div v-for="s in skipped" :key="s.duty_shift_id" class="skip">
            {{ s.duty_date }} {{ s.shift_name }}：{{ s.reason }}
          </div>
        </el-form-item>
      </template>

      <el-form-item label="请假原因">
        <el-input v-model="form.reason" type="textarea" :rows="3" maxlength="200" show-word-limit />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible(false)">取消</el-button>
      <el-button type="primary" :loading="loading" @click="submit">提交</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.week-nav { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.shift-grid { display: flex; flex-direction: column; gap: 4px; }
.skip { color: #e6a23c; font-size: 12px; }
.hint { color: #909399; font-size: 13px; }
</style>
