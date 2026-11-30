import { request } from '@/utils/request'

export interface DutyShiftItem {
  id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  actual_person_id: number
  status: string
  mark: string
}

export const api = {
  dashboard: () => request<any>('/dashboard'),
  roster: (from: string, to: string) =>
    request<DutyShiftItem[]>('/roster', { query: { date_from: from, date_to: to } }),
  leaveOptions: (from: string, to: string) =>
    request<{ available: any[]; skipped: any[] }>('/leaves/options', { query: { from, to } }),
  myLeaves: () => request<any[]>('/leaves'),
  createLeave: (data: Record<string, unknown>) => request<any>('/leaves', { method: 'POST', data }),
  withdrawLeave: (id: number) => request<any>(`/leaves/${id}/withdraw`, { method: 'POST' }),
  swaps: () => request<any[]>('/swaps'),
  substitutes: () => request<any[]>('/substitutes'),
  confirmSwap: (id: number) => request<any>(`/swaps/${id}/confirm`, { method: 'POST' }),
  rejectSwap: (id: number) => request<any>(`/swaps/${id}/reject`, { method: 'POST' }),
  confirmSubstitute: (id: number) => request<any>(`/substitutes/${id}/confirm`, { method: 'POST' }),
  rejectSubstitute: (id: number) => request<any>(`/substitutes/${id}/reject`, { method: 'POST' }),
  confirmCoverage: (id: number) => request<any>(`/coverages/${id}/confirm`, { method: 'POST' }),
  rejectCoverage: (id: number) => request<any>(`/coverages/${id}/reject`, { method: 'POST' }),
  myCoverages: () => request<any[]>('/coverages/mine'),
  dutyLogs: () => request<any[]>('/duty-logs'),
  createDutyLog: (data: Record<string, unknown>) => request<any>('/duty-logs', { method: 'POST', data }),
  safeDays: () => request<{ safe_days: number }>('/duty-logs/safe-days'),
  messages: () => request<any[]>('/messages'),
  readAll: () => request<any>('/messages/read-all', { method: 'POST' }),
}
