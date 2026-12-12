<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = defineProps<{
  mine: RosterItem[]
  theirs: RosterItem[]
  targetName: string
  warnings: string[]
}>()

function label(it: RosterItem): string {
  return `${dayjs(it.duty_date).format('MM-DD')} ${it.shift_name}`
}

const releasedText = computed(() => props.mine.map(label))
const receivedText = computed(() => props.theirs.map(label))
</script>

<template>
  <div class="card">
    <div class="section">
      <div class="title">你交出</div>
      <div class="chips">
        <span v-for="t in releasedText" :key="t" class="chip mine-chip">{{ t }}</span>
      </div>
    </div>

    <div class="section">
      <div class="title">{{ targetName }} 交出</div>
      <div class="chips">
        <span v-for="t in receivedText" :key="t" class="chip theirs-chip">{{ t }}</span>
      </div>
    </div>

    <div class="section">
      <div class="title">换完之后</div>
      <div class="line">你上 {{ receivedText.join('、') }}</div>
      <div class="line">{{ targetName }} 上 {{ releasedText.join('、') }}</div>
    </div>

    <div class="note">提交后需 {{ targetName }} 在变更中心确认，确认后生效</div>

    <div v-if="warnings.length > 0" class="warn">
      <div v-for="w in warnings" :key="w" class="warn-line">{{ w }}</div>
    </div>
  </div>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}
.section {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.title {
  font-size: 12px;
  font-weight: 700;
  color: #303133;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.chip {
  font-size: 11px;
  line-height: 16px;
  padding: 1px 6px;
  border-radius: 3px;
  border: 1px solid #e4e7ed;
}
.mine-chip {
  background: #dbeafe;
  border-color: #93c5fd;
  color: #1e40af;
}
.theirs-chip {
  background: #dcfce7;
  border-color: #86efac;
  color: #166534;
}
.line {
  font-size: 12px;
  color: #606266;
  line-height: 18px;
}
.note {
  font-size: 11px;
  color: #909399;
  background: #f5f7fa;
  border-radius: 4px;
  padding: 5px 7px;
}
.warn {
  display: flex;
  flex-direction: column;
  gap: 3px;
  background: #fef0f0;
  border: 1px solid #fde2e2;
  border-radius: 4px;
  padding: 5px 7px;
}
.warn-line {
  font-size: 11px;
  color: #f56c6c;
  line-height: 16px;
}
</style>
