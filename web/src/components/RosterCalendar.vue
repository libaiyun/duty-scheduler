<script setup lang="ts">
import dayjs from 'dayjs'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { RosterItem } from '@/api/types'
import { ensureHolidayYears, useHolidayTable, type HolidayInfo } from '@/composables/useHolidays'
import RosterCell from './RosterCell.vue'
import RosterDayList from './RosterDayList.vue'

const props = defineProps<{
  month: string            // 'YYYY-MM' format
  items: RosterItem[]      // ALL items for the visible window
  myId: number
  highlightedKeys: Set<string>
  highlightDate?: string
}>()

const emit = defineEmits<{
  (e: 'shift-click', payload: { items: RosterItem[]; shiftDefId: number; dutyDate: string; originalEvent?: MouseEvent }): void
}>()

const monthStart = computed(() => dayjs(props.month + '-01'))

/** 窄屏改用按日列表，避免 7 列挤压导致人名截断 */
const isMobile = ref(window.innerWidth < 768)
function onResize(): void { isMobile.value = window.innerWidth < 768 }
onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => window.removeEventListener('resize', onResize))

/** 只渲染实际需要的 5~6 周，避免尾部整行空白 */
const weeks = computed(() => {
  const start = monthStart.value.startOf('week')
  const end = monthStart.value.endOf('month').endOf('week')
  const n = Math.ceil((end.diff(start, 'day') + 1) / 7)
  return Array.from({ length: n }, (_, wi) =>
    Array.from({ length: 7 }, (_, di) => start.add(wi * 7 + di, 'day')),
  )
})

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  const key = day.format('YYYY-MM-DD')
  return props.items.filter((i) => i.duty_date === key)
}

const holidays = useHolidayTable()

/** 日历网格可能跨年，按覆盖到的年份预取节假日 */
const visibleYears = computed(() => {
  const flat = weeks.value.flat()
  return [flat[0].year(), flat[flat.length - 1].year()]
})
watch(visibleYears, (years) => { void ensureHolidayYears(years) }, { immediate: true })

function holidayOf(day: dayjs.Dayjs): HolidayInfo | undefined {
  return holidays.value[day.format('YYYY-MM-DD')]
}

function onShiftClick(day: dayjs.Dayjs, group: { items: RosterItem[]; shiftDefId: number; originalEvent?: MouseEvent }): void {
  emit('shift-click', {
    items: group.items,
    shiftDefId: group.shiftDefId,
    dutyDate: day.format('YYYY-MM-DD'),
    originalEvent: group.originalEvent,
  })
}
</script>

<template>
  <RosterDayList
    v-if="isMobile"
    :month="month"
    :items="items"
    :my-id="myId"
    :highlight-date="highlightDate"
    :holidays="holidays"
    @shift-click="emit('shift-click', $event)"
  />
  <div v-else class="calendar">
    <div class="weekday" v-for="(w, idx) in ['一', '二', '三', '四', '五', '六', '日']" :key="w"
         :class="{ weekend: idx >= 5 }">
      {{ w }}
    </div>

    <template v-for="(week, wi) in weeks" :key="wi">
      <RosterCell
        v-for="day in week"
        :key="day.format('YYYY-MM-DD')"
        :day="day"
        :items="itemsOf(day)"
        :my-id="myId"
        :month-start="monthStart"
        :highlighted-keys="highlightedKeys"
        :holiday="holidayOf(day)"
        @shift-click="(g) => onShiftClick(day, g)"
      />
    </template>
  </div>
</template>

<style scoped>
.calendar {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}

.weekday {
  text-align: center;
  color: #909399;
  font-size: 12px;
  padding: 4px 0;
  font-weight: 500;
}

.weekday.weekend {
  color: #f56c6c;
}
</style>
