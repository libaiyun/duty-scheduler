export type TagType = 'success' | 'info' | 'warning' | 'danger'

export const LEAVE_STATUS_TEXT: Record<string, string> = {
  pending: '待审批',
  awaiting_coverage: '待顶班',
  withdraw_pending: '撤回待审批',
  approved: '已生效',
  rejected: '已驳回',
  withdrawn: '已撤回',
  voided: '已作废',
}

export const LEAVE_STATUS_TAG: Record<string, TagType> = {
  pending: 'warning',
  awaiting_coverage: 'warning',
  withdraw_pending: 'warning',
  approved: 'success',
  rejected: 'danger',
  withdrawn: 'info',
  voided: 'info',
}

export const COVERAGE_STATUS_TEXT: Record<string, string> = {
  pending: '待确认',
  effective: '已确认',
  rejected: '被拒绝',
  revoked: '已撤销',
}

export const EVENT_TEXT: Record<string, string> = {
  submit: '提交请假',
  reject: '驳回请假',
  withdraw: '撤回请假',
  withdraw_request: '申请撤回',
  withdraw_agree: '同意撤回',
  withdraw_reject: '拒绝撤回',
  withdraw_cancel: '撤销撤回申请',
  void: '作废请假',
  assign: '指派顶班',
  reassign: '改派顶班',
  confirm: '确认顶班',
  force: '强制生效',
  revoke: '撤销顶班',
  coverage_reject: '拒绝顶班',
  approved: '请假通过',
}

export function leaveStatusText(status: string | null | undefined): string {
  if (!status) return ''
  return LEAVE_STATUS_TEXT[status] ?? status
}

export function coverageStatusText(status: string | null | undefined): string {
  if (!status) return '未指派'
  return COVERAGE_STATUS_TEXT[status] ?? status
}
