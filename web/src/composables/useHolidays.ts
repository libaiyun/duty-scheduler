import { shallowRef } from 'vue'

import { api } from '@/api/endpoints'

export interface HolidayInfo {
  name: string
  type: string
}

const table = shallowRef<Record<string, HolidayInfo>>({})
const loaded = new Set<number>()
const inflight = new Map<number, Promise<void>>()

async function loadYear(year: number): Promise<void> {
  if (loaded.has(year)) return
  const running = inflight.get(year)
  if (running) return running
  const task = api.holidays(year)
    .then((rows) => {
      const next = { ...table.value }
      rows.forEach((row) => { next[row.holiday_date] = { name: row.name, type: row.type } })
      table.value = next
      loaded.add(year)
    })
    .catch(() => { /* 节假日加载失败不影响排班展示 */ })
    .finally(() => inflight.delete(year))
  inflight.set(year, task)
  return task
}

/** 预取指定年份的节假日（已加载年份不会重复请求） */
export function ensureHolidayYears(years: number[]): Promise<void[]> {
  return Promise.all(Array.from(new Set(years)).filter((y) => !loaded.has(y)).map(loadYear))
}

export function useHolidayTable() {
  return table
}
