export type Role = 'operator' | 'maintenance' | 'director' | 'admin'

export interface TokenOut {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface PersonOut {
  id: number
  room_id: number | null
  name: string
  employee_no: string | null
  role: Role
  phone: string | null
  status: string
  username: string | null
}

export interface ShiftOut {
  id: number
  room_id: number
  name: string
  start_time: string
  end_time: string
  required_count: number
  color: string
  status: string
}

export interface PersonGroupIn {
  persons: number[]
}

export interface ShiftSequenceIn {
  shift_def_id: number
  sequence: PersonGroupIn[]
}

export interface TemplateIn {
  name: string
  description?: string | null
  effective_from: string
  shifts: ShiftSequenceIn[]
}

export interface PersonGroup {
  persons: number[]
}

export interface ShiftSequenceOut {
  shift_def_id: number
  sequence: PersonGroup[]
}

export interface TemplateVersionSummary {
  id: number
  template_id: number
  version_number: number
  parent_version_id: number | null
  effective_from: string
  cycle_days: number
  is_draft: boolean
  is_current: boolean
  change_note: string | null
  created_at: string | null
}

export interface TemplateVersionOut extends TemplateVersionSummary {
  shifts: ShiftSequenceOut[]
}

export interface TemplateOut {
  id: number
  room_id: number
  name: string
  description: string | null
  current_version_id: number | null
  current_version: TemplateVersionSummary | null
  has_draft: boolean
  draft_version: TemplateVersionSummary | null
  versions: TemplateVersionSummary[]
}

export interface VersionCreateIn {
  effective_from: string
  shifts: ShiftSequenceIn[]
  change_note?: string | null
}

export interface RosterItem {
  id: number
  duty_date: string
  shift_def_id: number
  slot_index: number
  shift_name: string
  start_time: string
  end_time: string
  required_count: number
  color: string
  original_person_id: number
  actual_person_id: number
  status: 'scheduled' | 'leave_pending' | 'covered' | 'conflict'
  mark: 'none' | 'swap' | 'cover' | 'substitute'
  leave_request_id: number | null
  coverage_id: number | null
  conflict_reason: string | null
  leave_status: string | null
  leave_id: number | null
  person_name: string
  original_person_name: string | null
}

export interface LeaveOption {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  reason: string | null
}

export interface LeavePick {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
}

export interface LeaveOut {
  id: number
  person_id: number
  person_name: string
  leave_type: string
  reason: string
  date_from: string
  date_to: string
  status: string
  reject_reason: string | null
  total_shifts: number
  covered_shifts: number
  created_at: string | null
  items: { duty_shift_id: number; duty_date: string; shift_name: string }[]
}

export interface LeaveDetailItem {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  started: boolean
  coverage_id: number | null
  coverage_status: string | null
  assignee_id: number | null
  assignee_name: string | null
  forced: boolean
}

export interface LeaveEvent {
  id: number
  type: string
  actor_id: number | null
  actor_name: string | null
  note: string | null
  created_at: string
}

export interface LeaveDetail {
  id: number
  person_id: number
  person_name: string
  leave_type: string
  reason: string
  date_from: string
  date_to: string
  status: string
  reject_reason: string | null
  approved_at: string | null
  created_at: string | null
  total_shifts: number
  covered_shifts: number
  items: LeaveDetailItem[]
  events: LeaveEvent[]
}

export interface Candidate {
  person_id: number
  name: string
  coverage_30d: number
  holiday: boolean
  conflict: boolean
}

export interface CoverageBrief {
  id: number
  assignee_id: number
  assignee_name: string
  status: string
  forced: boolean
}

export interface ShiftCandidates {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  candidates: Candidate[]
  coverage: CoverageBrief | null
}

export interface CoverageOut {
  id: number
  leave_request_id: number
  duty_shift_id: number
  assignee_id: number
  assigned_by: number
  forced: boolean
  status: string
  confirmed_at: string | null
  duty_date: string | null
  shift_name: string
  start_time: string
  end_time: string
  leave_person_name: string
  leave_type: string
}

export interface SwapShiftBrief {
  id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  person_id: number | null
  person_name: string
}

export interface SwapOut {
  id: number
  initiator_id: number
  target_id: number
  status: string
  initiator_shifts: SwapShiftBrief[]
  target_shifts: SwapShiftBrief[]
}

export interface SubstituteOut {
  id: number
  requester_id: number
  substitute_id: number
  duty_shift_id: number
  status: string
}

export interface SubstituteCandidate {
  person_id: number
  name: string
  conflict: boolean
}

export interface DutyLogOut {
  id: number
  duty_shift_id: number
  duty_date: string
  shift_name: string
  author_id: number
  author_name: string | null
  conclusion: 'normal' | 'abnormal'
  equipment_status: string | null
  issues_handling: string | null
  handover: string | null
  remark: string | null
  has_broadcast_incident: boolean
  editable: boolean
}

export interface MessageOut {
  id: number
  type: string
  title: string
  content: string
  ref_type: string | null
  ref_id: number | null
  is_read: boolean
  created_at: string
}

export interface DashShift {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  start_at: string
  end_at: string
  person_name: string
  original_person_name: string
  status: string
  mark: string
  minutes_until_start: number
  minutes_until_end: number
}

export interface DashboardOut {
  room_id: number | null
  today: string
  now: string
  weekday: string
  today_shifts: DashShift[]
  my_upcoming: {
    duty_shift_id: number
    duty_date: string
    shift_name: string
    start_time: string
    end_time: string
  }[]
  on_duty: DashShift | null
  next_shift: DashShift | null
  room_now: DashShift[]
  prev_shift: DashShift | null
  next_room_shift: DashShift | null
  recent_logs: {
    id: number
    duty_date: string
    shift_name: string
    author_name: string
    conclusion: string
    has_broadcast_incident: boolean
    created_at: string | null
  }[]
  weather: { city: string; temp: number; text: string; code: number } | null
  pending: Record<string, number>
  safe_days: number | null
  unread_messages: number
}

export interface AttendanceOut {
  year: number
  month: number
  columns: { id: number; name: string; color: string }[]
  rows: {
    person_id: number
    name: string
    role: Role
    status: string
    duty_counts: Record<string, number>
    total_duty: number
    leave_count: number
    cover_count: number
    substitute_count: number
  }[]
}
