import http from './client'
import type {
  AttendanceOut, CoverageOut, DashboardOut, DutyLogOut, LeaveDetail, LeaveOption, LeaveOut, MessageOut,
  PersonOut, RosterItem, ShiftCandidates, ShiftOut, SubstituteCandidate, SubstituteOut, SwapOut,
  TemplateIn, TemplateOut, TemplateVersionOut, TokenOut, VersionCreateIn,
} from './types'

export const api = {
  login: (username: string, password: string) =>
    http.post<TokenOut>('/auth/login', { username, password }).then((r) => r.data),

  bindCode: () => http.post<{ code: string; expires_at: string }>('/auth/miniapp/bind-code').then((r) => r.data),

  dashboard: (roomId?: number) =>
    http.get<DashboardOut>('/dashboard', { params: { room_id: roomId } }).then((r) => r.data),

  roster: (dateFrom: string, dateTo: string, roomId?: number) =>
    http.get<RosterItem[]>('/roster', { params: { date_from: dateFrom, date_to: dateTo, room_id: roomId } }).then((r) => r.data),
  exportRoster: (month: string, roomId?: number) =>
    http.get<Blob>('/roster/export', {
      params: { month, room_id: roomId },
      responseType: 'blob',
    }),
  rosterConflicts: (roomId?: number) =>
    http.get<RosterItem[]>('/roster/conflicts', { params: { room_id: roomId } }).then((r) => r.data),
  resolveConflict: (id: number, action: 'keep' | 'apply') =>
    http.post<RosterItem>(`/roster/conflicts/${id}/resolve`, { action }).then((r) => r.data),
  extendRoster: (roomId?: number) =>
    http.post<{ created: number }>('/roster/extend', null, { params: { room_id: roomId } }).then((r) => r.data),

  leaveOptions: (from: string, to: string) =>
    http.get<{ available: LeaveOption[]; skipped: LeaveOption[] }>('/leaves/options', { params: { from, to } }).then((r) => r.data),
  createLeave: (payload: {
    leave_type: string; reason: string; shift_ids?: number[]; date_from?: string; date_to?: string
  }) => http.post<LeaveOut>('/leaves', payload).then((r) => r.data),
  myLeaves: (status?: string) =>
    http.get<LeaveOut[]>('/leaves', { params: { status } }).then((r) => r.data),
  leaveDetail: (id: number) => http.get<LeaveDetail>(`/leaves/${id}`).then((r) => r.data),
  withdrawLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/withdraw`).then((r) => r.data),
  agreeWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/agree`).then((r) => r.data),
  rejectWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/reject`).then((r) => r.data),
  cancelWithdrawLeave: (id: number) =>
    http.post<LeaveOut>(`/leaves/${id}/withdraw/cancel`).then((r) => r.data),
  rejectLeave: (id: number, reason: string) =>
    http.post<LeaveOut>(`/leaves/${id}/reject`, { reason }).then((r) => r.data),
  voidLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/void`).then((r) => r.data),

  coverageCandidates: (leaveId: number) =>
    http.get<ShiftCandidates[]>(`/leaves/${leaveId}/coverage-candidates`).then((r) => r.data),
  myCoverages: () => http.get<CoverageOut[]>('/coverages/mine').then((r) => r.data),
  leaveCoverages: (leaveId: number) =>
    http.get<CoverageOut[]>(`/leaves/${leaveId}/coverages`).then((r) => r.data),
  batchAssign: (leaveId: number, assignments: { duty_shift_id: number; assignee_id: number }[]) =>
    http.post<{ succeeded: number[]; failed: { duty_shift_id: number; duty_date?: string; shift_name?: string; reason: string }[] }>(
      `/leaves/${leaveId}/coverages/batch-assign`, { assignments },
    ).then((r) => r.data),
  reassign: (coverageId: number, assigneeId: number) =>
    http.patch<CoverageOut>(`/coverages/${coverageId}/reassign`, { assignee_id: assigneeId }).then((r) => r.data),
  confirmCoverage: (id: number) => http.post<CoverageOut>(`/coverages/${id}/confirm`).then((r) => r.data),
  rejectCoverage: (id: number) => http.post<CoverageOut>(`/coverages/${id}/reject`).then((r) => r.data),
  forceCoverage: (id: number) => http.post<CoverageOut>(`/coverages/${id}/force`).then((r) => r.data),
  revokeCoverage: (id: number) => http.post<CoverageOut>(`/coverages/${id}/revoke`).then((r) => r.data),

  createSwap: (targetId: number, pairs: { initiator_shift_id: number; target_shift_id: number }[]) =>
    http.post<SwapOut>('/swaps', { target_id: targetId, pairs }).then((r) => r.data),
  swaps: () => http.get<SwapOut[]>('/swaps').then((r) => r.data),
  confirmSwap: (id: number) => http.post<SwapOut>(`/swaps/${id}/confirm`).then((r) => r.data),
  rejectSwap: (id: number) => http.post<SwapOut>(`/swaps/${id}/reject`).then((r) => r.data),
  directorRejectSwap: (id: number) => http.post<SwapOut>(`/swaps/${id}/director-reject`).then((r) => r.data),
  cancelSwap: (id: number) => http.post<SwapOut>(`/swaps/${id}/cancel`).then((r) => r.data),

  createSubstitute: (substituteId: number, dutyShiftId: number) =>
    http.post<SubstituteOut>('/substitutes', { substitute_id: substituteId, duty_shift_id: dutyShiftId }).then((r) => r.data),
  substitutes: () => http.get<SubstituteOut[]>('/substitutes').then((r) => r.data),
  confirmSubstitute: (id: number) => http.post<SubstituteOut>(`/substitutes/${id}/confirm`).then((r) => r.data),
  rejectSubstitute: (id: number) => http.post<SubstituteOut>(`/substitutes/${id}/reject`).then((r) => r.data),
  cancelSubstitute: (id: number) => http.post<SubstituteOut>(`/substitutes/${id}/cancel`).then((r) => r.data),
  substituteAvailability: (shiftIds: number[]) =>
    http.get<SubstituteCandidate[]>('/substitutes/availability', { params: { shift_ids: shiftIds.join(',') } }).then((r) => r.data),

  dutyLogs: (params: { room_id?: number; from?: string; to?: string }) =>
    http.get<DutyLogOut[]>('/duty-logs', { params: { room_id: params.room_id, date_from: params.from, date_to: params.to } }).then((r) => r.data),
  createDutyLog: (payload: {
    duty_shift_id: number; conclusion: 'normal' | 'abnormal'; equipment_status?: string
    issues_handling?: string; handover?: string; remark?: string; has_broadcast_incident?: boolean
  }) => http.post<DutyLogOut>('/duty-logs', payload).then((r) => r.data),
  updateDutyLog: (id: number, payload: Record<string, unknown>) =>
    http.patch<DutyLogOut>(`/duty-logs/${id}`, payload).then((r) => r.data),
  safeDays: (roomId?: number) =>
    http.get<{ room_id: number | null; safe_days: number }>('/duty-logs/safe-days', { params: { room_id: roomId } }).then((r) => r.data),

  attendanceMonthly: (year: number, month: number, roomId?: number) =>
    http.get<AttendanceOut>('/attendance/monthly', { params: { year, month, room_id: roomId } }).then((r) => r.data),
  attendancePerson: (personId: number, year: number, month: number) =>
    http.get<{ items: { duty_shift_id: number; duty_date: string; shift_name: string; kind: string; status: string }[] }>(
      `/attendance/person/${personId}`, { params: { year, month } },
    ).then((r) => r.data),

  messages: (unreadOnly = false) =>
    http.get<MessageOut[]>('/messages', { params: { unread_only: unreadOnly } }).then((r) => r.data),
  unreadCount: () => http.get<{ count: number }>('/messages/unread-count').then((r) => r.data),
  readMessage: (id: number) => http.post<MessageOut>(`/messages/${id}/read`).then((r) => r.data),
  readAllMessages: () => http.post('/messages/read-all').then((r) => r.data),

  persons: (roomId?: number) => http.get<PersonOut[]>('/persons', { params: { room_id: roomId } }).then((r) => r.data),
  stations: () => http.get<{ id: number; name: string; status: string }[]>('/stations').then((r) => r.data),
  createStation: (name: string) =>
    http.post<{ id: number; name: string }>('/stations', { name }).then((r) => r.data),
  rooms: () => http.get<{ id: number; station_id: number; name: string; status: string }[]>('/rooms').then((r) => r.data),
  createRoom: (stationId: number, name: string) =>
    http.post<{ id: number; station_id: number; name: string }>('/rooms', { station_id: stationId, name }).then((r) => r.data),
  createPerson: (payload: Record<string, unknown>) => http.post<PersonOut>('/persons', payload).then((r) => r.data),
  updatePerson: (id: number, payload: Record<string, unknown>) =>
    http.patch<PersonOut>(`/persons/${id}`, payload).then((r) => r.data),
  disablePerson: (id: number) => http.post<PersonOut>(`/persons/${id}/disable`).then((r) => r.data),
  enablePerson: (id: number) => http.post<PersonOut>(`/persons/${id}/enable`).then((r) => r.data),
  deletePerson: (id: number) => http.delete(`/persons/${id}`).then((r) => r.data),

  shifts: (roomId?: number) => http.get<ShiftOut[]>('/shifts', { params: { room_id: roomId } }).then((r) => r.data),
  createShift: (payload: Record<string, unknown>) => http.post<ShiftOut>('/shifts', payload).then((r) => r.data),
  updateShift: (id: number, payload: Record<string, unknown>) =>
    http.patch<ShiftOut>(`/shifts/${id}`, payload).then((r) => r.data),
  disableShift: (id: number) => http.post<ShiftOut>(`/shifts/${id}/disable`).then((r) => r.data),
  enableShift: (id: number) => http.post<ShiftOut>(`/shifts/${id}/enable`).then((r) => r.data),
  deleteShift: (id: number) => http.delete(`/shifts/${id}`).then((r) => r.data),

  // 模板（机房唯一）+ 版本历史
  template: (roomId?: number) =>
    http.get<TemplateOut | null>('/templates', { params: { room_id: roomId } }).then((r) => r.data),
  createTemplate: (payload: TemplateIn) =>
    http.post<TemplateOut>('/templates', payload).then((r) => r.data),
  getVersion: (templateId: number, versionId: number) =>
    http.get<TemplateVersionOut>(`/templates/${templateId}/versions/${versionId}`).then((r) => r.data),
  createVersion: (templateId: number, payload: VersionCreateIn) =>
    http.post<TemplateVersionOut>(`/templates/${templateId}/versions`, payload).then((r) => r.data),
  patchVersion: (templateId: number, versionId: number, payload: Partial<VersionCreateIn>) =>
    http.patch<TemplateVersionOut>(`/templates/${templateId}/versions/${versionId}`, payload).then((r) => r.data),
  deleteVersion: (templateId: number, versionId: number) =>
    http.delete(`/templates/${templateId}/versions/${versionId}`).then((r) => r.data),
  publishVersion: (templateId: number, versionId: number, days = 90) =>
    http.post<{ conflict_count: number; conflict_ids: number[]; actual_start: string; end_date: string; days: number; version_number: number }>(
      `/templates/${templateId}/versions/${versionId}/publish?days=${days}`,
    ).then((r) => r.data),
  previewVersion: (templateId: number, versionId: number, days = 90) =>
    http.post<{ preset_effective_from: string; actual_start: string; end_date: string; skipped_past_days: number; conflict_count: number; coverage_count: number; conflict_days: number; days: number }>(
      `/templates/${templateId}/versions/${versionId}/apply-preview?days=${days}`,
    ).then((r) => r.data),
  restoreVersion: (templateId: number, versionId: number) =>
    http.post<TemplateVersionOut>(`/templates/${templateId}/versions/${versionId}/restore`).then((r) => r.data),

  auditLogs: (params: Record<string, unknown>) => http.get('/audit-logs', { params }).then((r) => r.data),
  holidays: (year?: number) =>
    http.get<{ id: number; holiday_date: string; name: string; type: string }[]>('/system/holidays', { params: { year } }).then((r) => r.data),
  syncHolidays: (payload: { source: 'builtin' | 'url' | 'file'; year: number; url?: string; content?: string }) =>
    http.post<{ year: number; source: string; total: number; holiday_days: number; workdays: number }>('/system/holidays/sync', payload).then((r) => r.data),
  createHoliday: (payload: { holiday_date: string; name: string; type?: string }) =>
    http.post('/system/holidays', payload).then((r) => r.data),
  resetDemo: () => http.post('/system/reset-demo').then((r) => r.data),
}
