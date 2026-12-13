import type { RosterItem } from '@/api/types'

/** 按 shift_def_id 聚合，并按 start_time 排序 */
export function groupByShiftDef(items: RosterItem[]): RosterItem[][] {
  const map = new Map<number, RosterItem[]>()
  for (const it of items) {
    if (!map.has(it.shift_def_id)) map.set(it.shift_def_id, [])
    map.get(it.shift_def_id)!.push(it)
  }
  return Array.from(map.values()).sort((a, b) => a[0].start_time.localeCompare(b[0].start_time))
}

/** 组内是否含我 */
export function groupHasMe(group: RosterItem[], myId: number): boolean {
  return group.some((p) => p.actual_person_id === myId)
}

/** 组内是否有待审批请假 */
export function groupHasPendingLeave(group: RosterItem[]): boolean {
  return group.some((p) => p.leave_status === 'pending')
}

/** 状态角标：冲突 > 待审批假 > 请假 > 换班 > 顶班 > 代班 */
export function cornerMark(group: RosterItem[]): string {
  if (group.some((p) => p.status === 'conflict')) return '⚠'
  if (groupHasPendingLeave(group)) return '假'
  if (group.some((p) => p.status === 'leave_pending')) return '假'
  if (group.some((p) => p.mark === 'swap')) return '↔'
  if (group.some((p) => p.mark === 'cover')) return '↑'
  if (group.some((p) => p.mark === 'substitute')) return '→'
  return ''
}
