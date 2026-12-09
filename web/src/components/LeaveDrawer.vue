<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { LeaveOption, LeavePick } from '@/api/types'

const props = defineProps<{
  visible: boolean
  selected: LeavePick[]
  available: LeaveOption[]
  skipped: LeaveOption[]
  loading: boolean
  submitting: boolean
  rangeFrom: string
  rangeTo: string
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'toggle', pick: LeavePick): void
  (e: 'query', range: { from: string; to: string }): void
  (e: 'submit', payload: { leaveType: string; reason: string }): void
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const leaveType = ref('病假')
const remark = ref('')
const from = ref('')
const to = ref('')

const leaveTypes = ['病假', '事假', '年假', '婚假', '产假', '丧假', '其他']

const isNarrow = ref(window.innerWidth < 768)
const drawerSize = computed(() => (isNarrow.value ? '100%' : '480px'))

function onResize() {
  isNarrow.value = window.innerWidth < 768
}
onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => window.removeEventListener('resize', onResize))

watch(() => props.visible, (v) => {
  if (v) {
    leaveType.value = '病假'
    remark.value = ''
    from.value = props.rangeFrom
    to.value = props.rangeTo
  }
})

watch([() => props.rangeFrom, () => props.rangeTo], ([f, t]) => {
  if (props.visible) {
    from.value = f
    to.value = t
  }
})

const selectedIds = computed(() => new Set(props.selected.map((p) => p.duty_shift_id)))

function isSelected(id: number): boolean {
  return selectedIds.value.has(id)
}

function optionToPick(o: LeaveOption): LeavePick {
  return {
    duty_shift_id: o.duty_shift_id,
    duty_date: o.duty_date,
    shift_name: o.shift_name,
    start_time: o.start_time,
    end_time: o.end_time,
  }
}

function toggleOption(o: LeaveOption) {
  emit('toggle', optionToPick(o))
}

function removePick(p: LeavePick) {
  emit('toggle', p)
}

function query() {
  if (!from.value || !to.value) return
  emit('query', { from: from.value, to: to.value })
}

function submit() {
  if (!props.selected.length || props.submitting) return
  emit('submit', { leaveType: leaveType.value, reason: remark.value })
}
</script>

<template>
  <el-drawer
    v-model="dialogVisible"
    direction="rtl"
    :size="drawerSize"
    :close-on-click-modal="false"
    class="leave-drawer"
  >
    <template #header>
      <div>
        <div class="drawer-title">请假申请</div>
        <div class="drawer-sub">日历仅显示你的班次，可直接点选</div>
      </div>
    </template>

    <div class="section">
      <div class="section-title">按日期范围查找</div>
      <div class="range-row">
        <el-date-picker v-model="from" type="date" placeholder="开始日期" value-format="YYYY-MM-DD" size="small" style="width: 132px" />
        <span>至</span>
        <el-date-picker v-model="to" type="date" placeholder="结束日期" value-format="YYYY-MM-DD" size="small" style="width: 132px" />
        <el-button size="small" type="primary" plain :disabled="!from || !to || loading" @click="query">查询</el-button>
      </div>
    </div>

    <div class="section">
      <div class="section-title">可请班次（{{ available.length }}）</div>
      <div v-if="loading" class="hint">加载中…</div>
      <div v-else-if="!available.length && !skipped.length" class="hint">该范围内暂无你的班次</div>
      <div v-else-if="!available.length" class="hint">该范围内没有可请班次</div>
      <div v-for="o in available" :key="o.duty_shift_id" class="option-row" @click="toggleOption(o)">
        <el-checkbox :model-value="isSelected(o.duty_shift_id)" style="pointer-events: none" />
        <span class="option-text">{{ o.duty_date }} {{ o.shift_name }}</span>
        <span class="option-time">{{ o.start_time }}-{{ o.end_time }}</span>
      </div>
    </div>

    <div v-if="skipped.length" class="section">
      <div class="section-title">不可请班次（{{ skipped.length }}）</div>
      <div v-for="o in skipped" :key="o.duty_shift_id" class="option-row skipped">
        <span class="option-text">{{ o.duty_date }} {{ o.shift_name }}</span>
        <span class="option-time">{{ o.start_time }}-{{ o.end_time }}</span>
        <span class="reason">{{ o.reason }}</span>
      </div>
    </div>

    <div class="section">
      <div class="section-title">已选班次（{{ selected.length }}）</div>
      <div v-if="!selected.length" class="hint">尚未选择班次，可点日历或上方列表</div>
      <div v-else class="chips">
        <el-tag v-for="p in selected" :key="p.duty_shift_id" size="small" closable @close="removePick(p)">
          {{ p.duty_date }} {{ p.shift_name }} {{ p.start_time }}-{{ p.end_time }}
        </el-tag>
      </div>
    </div>

    <div class="section">
      <div class="section-title">请假类型</div>
      <el-radio-group v-model="leaveType" size="small">
        <el-radio-button v-for="t in leaveTypes" :key="t" :value="t">{{ t }}</el-radio-button>
      </el-radio-group>
    </div>

    <div class="section">
      <div class="section-title">备注</div>
      <el-input v-model="remark" type="textarea" :rows="2" placeholder="备注（选填）" />
    </div>

    <el-alert type="warning" :closable="false" show-icon>
      提交后进入「等待顶班」状态，主任将为这些班次分配顶班人员。
    </el-alert>

    <template #footer>
      <el-button @click="dialogVisible = false">取消</el-button>
      <el-button type="danger" :disabled="!selected.length" :loading="submitting" @click="submit">
        提交请假
      </el-button>
    </template>
  </el-drawer>
</template>

<style scoped>
.drawer-title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.drawer-sub {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

.section {
  margin-bottom: 18px;
}

.section-title {
  font-size: 13px;
  font-weight: 600;
  color: #606266;
  margin-bottom: 8px;
}

.range-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.hint {
  font-size: 12px;
  color: #909399;
  padding: 6px 0;
}

.option-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 6px 0;
  border-bottom: 1px solid #f5f5f5;
  cursor: pointer;
}

.option-row:hover {
  background: #f5f7fa;
}

.option-row.skipped {
  color: #c0c4cc;
  cursor: not-allowed;
}

.option-row.skipped:hover {
  background: transparent;
}

.option-text {
  flex: 1;
}

.option-time {
  color: #909399;
}

.option-row.skipped .option-time,
.option-row.skipped .option-text {
  color: #c0c4cc;
}

.reason {
  color: #f56c6c;
  font-size: 11px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
