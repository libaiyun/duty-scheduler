<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = defineProps<{
  mine: RosterItem[]
  theirs: RosterItem[]
  targetName: string
  warnings: string[]
  /** 当前月全部 roster，用于计算换前我的班表（含保留班） */
  items: RosterItem[]
  myId: number
}>()

function label(it: RosterItem): string {
  return `${dayjs(it.duty_date).format('MM-DD')} ${it.shift_name}`
}

const releasedText = computed(() => props.mine.map(label))
const receivedText = computed(() => props.theirs.map(label))

const mineIds = computed(() => new Set(props.mine.map((i) => i.id)))

/** 按涉及日期分组的「换前 → 换后」对照（仅看我，仅涉及日期） */
const rows = computed(() => {
  const dateSet = new Set<string>()
  props.mine.forEach((i) => dateSet.add(i.duty_date))
  props.theirs.forEach((i) => dateSet.add(i.duty_date))
  return [...dateSet].sort().map((d) => {
    const before = props.items
      .filter((i) => i.original_person_id === props.myId && i.duty_date === d)
      .sort((a, b) => a.start_time.localeCompare(b.start_time))
      .map((item) => ({ item, out: mineIds.value.has(item.id) }))
    const afterKeep = before.filter((b) => !b.out).map((b) => b.item)
    const afterNew = props.theirs.filter((i) => i.duty_date === d)
    return { date: d, before, afterKeep, afterNew, afterCount: afterKeep.length + afterNew.length }
  })
})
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
      <div class="title">你的班表变化（换前 → 换后）</div>
      <div class="cmp-head"><span></span><span>换前</span><span>换后</span></div>
      <div v-for="r in rows" :key="r.date" class="cmp-row">
        <div class="cmp-date">{{ dayjs(r.date).format('MM-DD') }}</div>
        <div class="cmp-cell">
          <span v-if="r.before.length === 0" class="empty">—</span>
          <span v-for="b in r.before" :key="b.item.id" class="chip" :class="b.out ? 'out' : 'keep'">{{ b.item.shift_name }}</span>
        </div>
        <div class="cmp-cell">
          <span v-if="r.afterCount === 0" class="empty">—</span>
          <span v-for="i in r.afterKeep" :key="'k' + i.id" class="chip keep">{{ i.shift_name }}</span>
          <span v-for="i in r.afterNew" :key="'n' + i.id" class="chip new">{{ i.shift_name }}</span>
          <span v-if="r.afterCount > 1" class="dup">{{ r.afterCount }}班!</span>
        </div>
      </div>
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
.cmp-head,
.cmp-row {
  display: grid;
  grid-template-columns: 52px 1fr 1fr;
  gap: 6px;
  align-items: start;
}
.cmp-head {
  font-size: 11px;
  color: #909399;
  border-bottom: 1px solid #ebeef5;
  padding-bottom: 4px;
}
.cmp-row { padding: 6px 0; border-bottom: 1px dashed #f0f0f0; }
.cmp-date { font-size: 12px; font-weight: 600; color: #303133; }
.cmp-cell { display: flex; flex-wrap: wrap; gap: 3px; align-items: center; }
.empty { font-size: 11px; color: #c0c4cc; }
.chip.out { background: #fef0f0; border-color: #fbc4c4; color: #c45656; text-decoration: line-through; }
.chip.keep { background: #f4f4f5; border-color: #e4e7ed; color: #909399; }
.chip.new { background: #dcfce7; border-color: #86efac; color: #166534; }
.dup { color: #f56c6c; font-size: 10px; font-weight: 700; margin-left: 2px; }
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
