# 值班管理系统 · Web 前端 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: 使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务执行。步骤用 `- [ ]` 复选框跟踪。

**Goal:** 交付 Vue 3 响应式 Web 端，覆盖「登录 → 看班 → 请假 → 审批顶班 → 换班/代班 → 填日志 → 看考勤」全链路，并包含人员、排班配置与系统管理。

**Architecture:** 单页应用。`api/` 封装 axios 与全部后端调用；`stores/` 保存登录态；`views/` 一页一职责；`components/` 只放可复用日历/弹窗。所有权限过滤在前端做展示层裁剪，真正的越权拒绝由后端保证。

**Tech Stack:** Vue 3.5 + TypeScript + Vite 5 + Element Plus 2.8 + Pinia 2 + Vue Router 4 + axios + dayjs。

---

## 约定

- 工作目录 `C:\Users\11030\Documents\Trae-CN\temp_20261130_01`，前端目录 `web/`。
- 开发代理：`/api` → `http://localhost:8000`；生产由 Nginx 同源转发。
- 每个任务结束执行 `npm run build`（含 `vue-tsc --noEmit` 类型检查），必须 0 错误。
- 角色常量：`operator` 值机员、`maintenance` 检修班、`director` 机房主任、`admin` 管理员。
- 统一错误提示：后端返回 `{"error": {"code", "message"}}`，axios 拦截器弹出 `message`。

---

## Task 1: 脚手架、API 客户端、登录态与登录页

**Files:**
- Create: `web/package.json`
- Create: `web/tsconfig.json`
- Create: `web/vite.config.ts`
- Create: `web/index.html`
- Create: `web/.env.development`
- Create: `web/src/main.ts`
- Create: `web/src/App.vue`
- Create: `web/src/styles/index.css`
- Create: `web/src/api/client.ts`
- Create: `web/src/api/types.ts`
- Create: `web/src/api/endpoints.ts`
- Create: `web/src/stores/auth.ts`
- Create: `web/src/router/index.ts`
- Create: `web/src/views/LoginView.vue`

- [ ] **Step 1: 写工程配置**

`web/package.json`
```json
{
  "name": "duty-web",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "@element-plus/icons-vue": "^2.3.1",
    "axios": "^1.7.7",
    "dayjs": "^1.11.13",
    "element-plus": "^2.8.4",
    "pinia": "^2.2.4",
    "vue": "^3.5.11",
    "vue-router": "^4.4.5"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.1.4",
    "typescript": "^5.6.2",
    "vite": "^5.4.8",
    "vue-tsc": "^2.1.6"
  }
}
```

`web/tsconfig.json`
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true,
    "esModuleInterop": true,
    "jsx": "preserve",
    "types": ["vite/client"],
    "baseUrl": ".",
    "paths": { "@/*": ["src/*"] }
  },
  "include": ["src/**/*.ts", "src/**/*.d.ts", "src/**/*.vue"]
}
```

`web/vite.config.ts`
```ts
import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true } },
  },
})
```

`web/index.html`
```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>值班管理系统</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

`web/.env.development`
```
VITE_API_BASE=/api/v1
```

- [ ] **Step 2: 写入口与全局样式**

`web/src/main.ts`
```ts
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import 'element-plus/dist/index.css'
import './styles/index.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
```

`web/src/App.vue`
```vue
<template>
  <router-view />
</template>
```

`web/src/styles/index.css`
```css
:root {
  --duty-bg: #f5f7fa;
  --duty-sidebar: #1f2d3d;
}

html,
body,
#app {
  height: 100%;
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  background: var(--duty-bg);
}

.page {
  padding: 16px;
}

.page-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

@media (max-width: 768px) {
  .page {
    padding: 8px;
  }
}
```

- [ ] **Step 3: 写类型与 API 客户端**

`web/src/api/types.ts`
```ts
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

export interface SlotOut {
  day_index: number
  shift_def_id: number
  person_id: number
  slot_index: number
}

export interface TemplateOut {
  id: number
  room_id: number
  version: number
  cycle_days: number
  effective_from: string
  status: string
  slots: SlotOut[]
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
  person_name?: string
}

export interface LeaveOption {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  start_time: string
  end_time: string
  reason: string | null
}

export interface LeaveOut {
  id: number
  person_id: number
  leave_type: string
  reason: string
  date_from: string
  date_to: string
  status: string
  items: { duty_shift_id: number; duty_date: string; shift_name: string }[]
}

export interface Candidate {
  person_id: number
  name: string
  coverage_30d: number
  holiday: boolean
  conflict: boolean
}

export interface ShiftCandidates {
  duty_shift_id: number
  duty_date: string
  shift_name: string
  candidates: Candidate[]
}

export interface CoverageOut {
  id: number
  duty_shift_id: number
  assignee_id: number
  status: string
  forced: boolean
}

export interface SwapOut {
  id: number
  initiator_id: number
  target_id: number
  status: string
}

export interface SubstituteOut {
  id: number
  requester_id: number
  substitute_id: number
  duty_shift_id: number
  status: string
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

export interface DashboardOut {
  room_id: number | null
  today: string
  today_shifts: {
    duty_shift_id: number
    shift_name: string
    start_time: string
    end_time: string
    person_name: string | null
    status: string
    mark: string
  }[]
  my_upcoming: {
    duty_shift_id: number
    duty_date: string
    shift_name: string
    start_time: string
    end_time: string
  }[]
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
```

`web/src/api/client.ts`
```ts
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

const ACCESS_KEY = 'duty_access'
const REFRESH_KEY = 'duty_refresh'

export const tokens = {
  get access(): string | null {
    return localStorage.getItem(ACCESS_KEY)
  },
  get refresh(): string | null {
    return localStorage.getItem(REFRESH_KEY)
  },
  set(access: string, refresh: string): void {
    localStorage.setItem(ACCESS_KEY, access)
    localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear(): void {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

export interface ApiErrorBody {
  error: { code: string; message: string }
}

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE ?? '/api/v1',
  timeout: 20000,
})

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokens.access
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

let refreshing: Promise<boolean> | null = null

async function refreshTokens(): Promise<boolean> {
  const refresh = tokens.refresh
  if (!refresh) return false
  try {
    const { data } = await axios.post(`${http.defaults.baseURL}/auth/refresh`, { refresh_token: refresh })
    tokens.set(data.access_token, data.refresh_token)
    return true
  } catch {
    tokens.clear()
    return false
  }
}

http.interceptors.response.use(
  (resp) => resp,
  async (error: AxiosError<ApiErrorBody>) => {
    const config = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined
    const status = error.response?.status
    const url = config?.url ?? ''
    if (status === 401 && config && !config._retried && !url.includes('/auth/login') && !url.includes('/auth/refresh')) {
      config._retried = true
      refreshing = refreshing ?? refreshTokens().finally(() => { refreshing = null })
      if (await refreshing) return http(config)
      tokens.clear()
      if (location.pathname !== '/login') location.href = '/login'
    }
    const message = error.response?.data?.error?.message ?? '网络异常，请稍后重试'
    ElMessage.error(message)
    return Promise.reject(error)
  },
)

export default http
```

`web/src/api/endpoints.ts`
```ts
import http from './client'
import type {
  AttendanceOut, CoverageOut, DashboardOut, DutyLogOut, LeaveOption, LeaveOut, MessageOut,
  PersonOut, RosterItem, ShiftCandidates, ShiftOut, SubstituteOut, SwapOut, TemplateOut, TokenOut,
} from './types'

export const api = {
  login: (username: string, password: string) =>
    http.post<TokenOut>('/auth/login', { username, password }).then((r) => r.data),

  bindCode: () => http.post<{ code: string; expires_at: string }>('/auth/miniapp/bind-code').then((r) => r.data),

  dashboard: (roomId?: number) =>
    http.get<DashboardOut>('/dashboard', { params: { room_id: roomId } }).then((r) => r.data),

  roster: (dateFrom: string, dateTo: string, roomId?: number) =>
    http.get<RosterItem[]>('/roster', { params: { date_from: dateFrom, date_to: dateTo, room_id: roomId } }).then((r) => r.data),
  rosterConflicts: (roomId?: number) =>
    http.get<RosterItem[]>('/roster/conflicts', { params: { room_id: roomId } }).then((r) => r.data),
  resolveConflict: (id: number, action: 'keep' | 'apply') =>
    http.post<RosterItem>(`/roster/conflicts/${id}/resolve`, { action }).then((r) => r.data),
  extendRoster: (roomId?: number) =>
    http.post('/roster/extend', null, { params: { room_id: roomId } }).then((r) => r.data),

  leaveOptions: (from: string, to: string) =>
    http.get<{ available: LeaveOption[]; skipped: LeaveOption[] }>('/leaves/options', { params: { from, to } }).then((r) => r.data),
  createLeave: (payload: {
    leave_type: string; reason: string; shift_ids?: number[]; date_from?: string; date_to?: string
  }) => http.post<LeaveOut>('/leaves', payload).then((r) => r.data),
  myLeaves: () => http.get<LeaveOut[]>('/leaves').then((r) => r.data),
  withdrawLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/withdraw`).then((r) => r.data),
  rejectLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/reject`).then((r) => r.data),
  voidLeave: (id: number) => http.post<LeaveOut>(`/leaves/${id}/void`).then((r) => r.data),

  coverageCandidates: (leaveId: number) =>
    http.get<ShiftCandidates[]>(`/leaves/${leaveId}/coverage-candidates`).then((r) => r.data),
  leaveCoverages: (leaveId: number) =>
    http.get<CoverageOut[]>(`/leaves/${leaveId}/coverages`).then((r) => r.data),
  batchAssign: (leaveId: number, assignments: { duty_shift_id: number; assignee_id: number }[]) =>
    http.post<{ succeeded: number[]; failed: { duty_shift_id: number; reason: string }[] }>(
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
  readMessage: (id: number) => http.post<MessageOut>(`/messages/${id}/read`).then((r) => r.data),
  readAllMessages: () => http.post('/messages/read-all').then((r) => r.data),

  persons: (roomId?: number) => http.get<PersonOut[]>('/persons', { params: { room_id: roomId } }).then((r) => r.data),
  rooms: () => http.get<{ id: number; station_id: number; name: string }[]>('/rooms').then((r) => r.data),
  createPerson: (payload: Record<string, unknown>) => http.post<PersonOut>('/persons', payload).then((r) => r.data),
  updatePerson: (id: number, payload: Record<string, unknown>) =>
    http.patch<PersonOut>(`/persons/${id}`, payload).then((r) => r.data),
  disablePerson: (id: number) => http.post<PersonOut>(`/persons/${id}/disable`).then((r) => r.data),
  enablePerson: (id: number) => http.post<PersonOut>(`/persons/${id}/enable`).then((r) => r.data),

  shifts: (roomId?: number) => http.get<ShiftOut[]>('/shifts', { params: { room_id: roomId } }).then((r) => r.data),
  createShift: (payload: Record<string, unknown>) => http.post<ShiftOut>('/shifts', payload).then((r) => r.data),
  updateShift: (id: number, payload: Record<string, unknown>) =>
    http.patch<ShiftOut>(`/shifts/${id}`, payload).then((r) => r.data),
  disableShift: (id: number) => http.post<ShiftOut>(`/shifts/${id}/disable`).then((r) => r.data),

  templates: (roomId?: number) => http.get<TemplateOut[]>('/templates', { params: { room_id: roomId } }).then((r) => r.data),
  createTemplate: (payload: Record<string, unknown>) => http.post<TemplateOut>('/templates', payload).then((r) => r.data),
  applyTemplate: (templateId: number) => http.post(`/roster/${templateId}/apply`).then((r) => r.data),

  auditLogs: (params: Record<string, unknown>) => http.get('/audit-logs', { params }).then((r) => r.data),
  holidays: () => http.get<{ id: number; holiday_date: string; name: string; type: string }[]>('/system/holidays').then((r) => r.data),
  createHoliday: (payload: { holiday_date: string; name: string; type?: string }) =>
    http.post('/system/holidays', payload).then((r) => r.data),
  resetDemo: () => http.post('/system/reset-demo').then((r) => r.data),
}
```

- [ ] **Step 4: 写登录态与路由**

`web/src/stores/auth.ts`
```ts
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api } from '@/api/endpoints'
import { tokens } from '@/api/client'
import type { Role } from '@/api/types'

interface CurrentUser {
  id: number
  role: Role
  roomId: number | null
  username: string
}

function decodePayload(token: string): { sub: string; role: Role; room_id: number | null } {
  const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(base64))
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<CurrentUser | null>(hydrate())

  function hydrate(): CurrentUser | null {
    const access = tokens.access
    if (!access) return null
    try {
      const payload = decodePayload(access)
      return {
        id: Number(payload.sub),
        role: payload.role,
        roomId: payload.room_id,
        username: localStorage.getItem('duty_username') ?? '',
      }
    } catch {
      tokens.clear()
      return null
    }
  }

  const isLoggedIn = computed(() => user.value !== null)
  const isDirector = computed(() => user.value?.role === 'director')
  const isAdmin = computed(() => user.value?.role === 'admin')
  const canManage = computed(() => isDirector.value || isAdmin.value)

  async function login(username: string, password: string): Promise<void> {
    const data = await api.login(username, password)
    tokens.set(data.access_token, data.refresh_token)
    localStorage.setItem('duty_username', username)
    user.value = hydrate()
  }

  function logout(): void {
    tokens.clear()
    localStorage.removeItem('duty_username')
    user.value = null
  }

  return { user, isLoggedIn, isDirector, isAdmin, canManage, login, logout }
})
```

`web/src/router/index.ts`
```ts
import { createRouter, createWebHistory } from 'vue-router'

import { tokens } from '@/api/client'

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    children: [
      { path: '', redirect: '/dashboard' },
      { path: 'dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: '首页' } },
      { path: 'roster', name: 'roster', component: () => import('@/views/RosterView.vue'), meta: { title: '排班日历' } },
      { path: 'leaves', name: 'leaves', component: () => import('@/views/LeavesView.vue'), meta: { title: '我的请假' } },
      { path: 'approval', name: 'approval', component: () => import('@/views/ApprovalView.vue'), meta: { title: '审批与顶班', roles: ['director'] } },
      { path: 'changes', name: 'changes', component: () => import('@/views/ChangesView.vue'), meta: { title: '变更中心' } },
      { path: 'logs', name: 'logs', component: () => import('@/views/DutyLogsView.vue'), meta: { title: '值班日志' } },
      { path: 'attendance', name: 'attendance', component: () => import('@/views/AttendanceView.vue'), meta: { title: '考勤统计' } },
      { path: 'messages', name: 'messages', component: () => import('@/views/MessagesView.vue'), meta: { title: '消息中心' } },
      { path: 'profile', name: 'profile', component: () => import('@/views/ProfileView.vue'), meta: { title: '个人中心' } },
      { path: 'admin/persons', name: 'admin-persons', component: () => import('@/views/admin/PersonsView.vue'), meta: { title: '人员管理', roles: ['director', 'admin'] } },
      { path: 'admin/shifts', name: 'admin-shifts', component: () => import('@/views/admin/ShiftsView.vue'), meta: { title: '班次配置', roles: ['director'] } },
      { path: 'admin/templates', name: 'admin-templates', component: () => import('@/views/admin/TemplatesView.vue'), meta: { title: '排班模板', roles: ['director'] } },
      { path: 'admin/audit', name: 'admin-audit', component: () => import('@/views/admin/AuditView.vue'), meta: { title: '操作日志', roles: ['director', 'admin'] } },
      { path: 'admin/system', name: 'admin-system', component: () => import('@/views/admin/SystemView.vue'), meta: { title: '系统管理', roles: ['admin'] } },
      { path: 'admin/wizard', name: 'admin-wizard', component: () => import('@/views/admin/WizardView.vue'), meta: { title: '初始化向导', roles: ['director', 'admin'] } },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  if (to.meta.public) return true
  if (!tokens.access) return { path: '/login', query: { redirect: to.fullPath } }
  const roles = to.meta.roles as string[] | undefined
  if (roles) {
    const token = tokens.access
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    if (!roles.includes(payload.role)) return { path: '/dashboard' }
  }
  return true
})

export default router
```

`web/src/views/LoginView.vue`
```vue
<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loading = ref(false)
const form = reactive({ username: '', password: '' })

async function submit(): Promise<void> {
  if (!form.username || !form.password) return
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    await router.replace((route.query.redirect as string) || '/dashboard')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <el-card class="login-card">
      <h2>广播电视台站值班管理系统</h2>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="账号">
          <el-input v-model="form.username" placeholder="请输入账号" autocomplete="username" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" show-password placeholder="请输入密码" autocomplete="current-password" />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" style="width: 100%">登录</el-button>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  background: linear-gradient(135deg, #1f2d3d, #3a5169);
}
.login-card {
  width: 360px;
  max-width: 92vw;
}
h2 {
  margin: 0 0 20px;
  font-size: 20px;
  text-align: center;
}
</style>
```

- [ ] **Step 5: 安装依赖并构建**

Run:
```bash
cd web
npm install
npm run build
```
Expected: 构建成功（`dist/` 生成，0 类型错误）。此时 `AppLayout.vue` 尚未创建，路由懒加载不会在构建时报错，但为避免运行时报错，Task 2 立即补上。

- [ ] **Step 6: Commit**

```bash
git add web && git commit -m "feat(web): scaffold vue3 app with api client and login"
```

---

## Task 2: 主布局与角色菜单

**Files:**
- Create: `web/src/layouts/AppLayout.vue`

- [ ] **Step 1: 写响应式布局**

`web/src/layouts/AppLayout.vue`
```vue
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const collapsed = ref(false)

const roleLabel: Record<string, string> = {
  operator: '值机员', maintenance: '检修班', director: '机房主任', admin: '管理员',
}

interface MenuItem { path: string; label: string; roles?: string[] }

const menus = computed<MenuItem[]>(() => {
  const base: MenuItem[] = [
    { path: '/dashboard', label: '首页' },
    { path: '/roster', label: '排班日历' },
    { path: '/leaves', label: '我的请假' },
    { path: '/changes', label: '变更中心' },
    { path: '/logs', label: '值班日志' },
    { path: '/attendance', label: '考勤统计' },
    { path: '/messages', label: '消息中心' },
  ]
  if (auth.isDirector) base.push({ path: '/approval', label: '审批与顶班' })
  if (auth.isDirector || auth.isAdmin) {
    base.push({ path: '/admin/persons', label: '人员管理' })
    base.push({ path: '/admin/audit', label: '操作日志' })
  }
  if (auth.isDirector) {
    base.push({ path: '/admin/shifts', label: '班次配置' })
    base.push({ path: '/admin/templates', label: '排班模板' })
  }
  if (auth.isAdmin) base.push({ path: '/admin/system', label: '系统管理' })
  if (auth.canManage) base.push({ path: '/admin/wizard', label: '初始化向导' })
  base.push({ path: '/profile', label: '个人中心' })
  return base
})

function logout(): void {
  auth.logout()
  router.replace('/login')
}
</script>

<template>
  <el-container class="layout">
    <el-aside v-if="!collapsed" class="aside" width="200px">
      <div class="brand">值班管理</div>
      <el-menu :default-active="route.path" router background-color="#1f2d3d" text-color="#cfd8e3" active-text-color="#409eff">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">{{ item.label }}</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <div class="left">
          <el-button text @click="collapsed = !collapsed">{{ collapsed ? '☰' : '«' }}</el-button>
          <span class="title">{{ route.meta.title }}</span>
        </div>
        <div class="right">
          <span class="who">{{ auth.user?.username }}（{{ roleLabel[auth.user?.role ?? ''] }}）</span>
          <el-button text type="primary" @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main>
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout { height: 100%; }
.aside { background: var(--duty-sidebar); }
.brand { color: #fff; font-weight: 600; padding: 18px 20px; }
.aside :deep(.el-menu) { border-right: none; }
.header { display: flex; align-items: center; justify-content: space-between; background: #fff; border-bottom: 1px solid #e4e7ed; }
.left { display: flex; align-items: center; gap: 8px; }
.title { font-weight: 600; }
.right { display: flex; align-items: center; gap: 8px; }
.who { color: #606266; font-size: 13px; }
@media (max-width: 768px) {
  .aside { position: fixed; z-index: 10; height: 100%; }
  .who { display: none; }
}
</style>
```

- [ ] **Step 2: 手动验证**

Run: `npm run dev`，浏览器打开 `http://localhost:5173`，登录后应看到侧边栏与顶部栏；管理员与主任菜单项不同；窄屏下侧边栏浮层化。

- [ ] **Step 3: Commit**

```bash
git add web/src/layouts && git commit -m "feat(web): responsive shell layout with role-based menu"
```

---

## Task 3: 首页驾驶舱

**Files:**
- Create: `web/src/views/DashboardView.vue`

- [ ] **Step 1: 写页面**

`web/src/views/DashboardView.vue`
```vue
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { DashboardOut } from '@/api/types'

const router = useRouter()
const data = ref<DashboardOut | null>(null)
const loading = ref(false)

const markLabel: Record<string, string> = { none: '', swap: '换', cover: '顶', substitute: '代' }

async function load(): Promise<void> {
  loading.value = true
  try {
    data.value = await api.dashboard()
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title"><h3>今日值班</h3></div>
    <el-row :gutter="12">
      <el-col :xs="24" :md="16">
        <el-card>
          <div v-if="!data?.today_shifts.length" class="empty">今日暂无排班</div>
          <div v-for="item in data?.today_shifts" :key="item.duty_shift_id" class="shift-row">
            <el-tag effect="plain">{{ item.shift_name }}</el-tag>
            <span class="time">{{ item.start_time }} - {{ item.end_time }}</span>
            <span class="person">{{ item.person_name ?? '未指派' }}</span>
            <el-tag v-if="item.mark !== 'none'" type="warning" size="small">{{ markLabel[item.mark] }}</el-tag>
            <el-tag v-if="item.status === 'leave_pending'" type="danger" size="small">请假中·待顶班</el-tag>
            <el-tag v-if="item.status === 'conflict'" type="danger" size="small">冲突</el-tag>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="8">
        <el-card class="stat">
          <div class="num">{{ data?.safe_days ?? 0 }}</div>
          <div class="label">安全播出天数</div>
        </el-card>
        <el-card class="stat">
          <div class="num">{{ data?.unread_messages ?? 0 }}</div>
          <div class="label">未读消息</div>
          <el-button text type="primary" @click="router.push('/messages')">查看</el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="12" style="margin-top: 12px">
      <el-col :xs="24" :md="12">
        <el-card>
          <template #header>我的近期班次</template>
          <el-table :data="data?.my_upcoming ?? []" size="small">
            <el-table-column prop="duty_date" label="日期" width="110" />
            <el-table-column prop="shift_name" label="班次" />
            <el-table-column label="时间">
              <template #default="{ row }">{{ row.start_time }} - {{ row.end_time }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card>
          <template #header>待办</template>
          <div class="todo" @click="router.push('/changes')">
            <span>待我确认（顶班/换班/代班）</span>
            <b>{{ (data?.pending.coverages ?? 0) + (data?.pending.swaps ?? 0) + (data?.pending.substitutes ?? 0) }}</b>
          </div>
          <div v-if="data?.pending.leaves !== undefined" class="todo" @click="router.push('/approval')">
            <span>待审批请假</span><b>{{ data.pending.leaves }}</b>
          </div>
          <div v-if="data?.pending.leave_pending !== undefined" class="todo" @click="router.push('/approval')">
            <span>待顶班班次</span><b>{{ data.pending.leave_pending }}</b>
          </div>
          <div v-if="data?.pending.conflicts !== undefined" class="todo" @click="router.push('/roster')">
            <span>排班冲突待处理</span><b>{{ data.pending.conflicts }}</b>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.shift-row { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.time { color: #606266; font-size: 13px; }
.person { flex: 1; }
.stat { text-align: center; margin-bottom: 12px; }
.num { font-size: 30px; font-weight: 700; color: #409eff; }
.label { color: #909399; font-size: 13px; }
.todo { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px dashed #ebeef5; cursor: pointer; }
.empty { color: #909399; padding: 12px 0; }
</style>
```

- [ ] **Step 2: 构建并手动验证**

Run: `npm run build`（0 错误）。启动后端与前端，登录后首页显示今日班次、安全天数与待办计数。

- [ ] **Step 3: Commit**

```bash
git add web/src/views/DashboardView.vue && git commit -m "feat(web): dashboard with today shifts and pending todos"
```

---

## Task 4: 排班日历（月/周）与冲突处理

**Files:**
- Create: `web/src/views/RosterView.vue`
- Create: `web/src/components/RosterCalendar.vue`

- [ ] **Step 1: 写日历组件**

`web/src/components/RosterCalendar.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { computed } from 'vue'

import type { RosterItem } from '@/api/types'

const props = defineProps<{
  month: string
  items: RosterItem[]
  myId: number
  selectedId: number | null
}>()

const emit = defineEmits<{
  (e: 'pick', item: RosterItem): void
}>()

const markLabel: Record<string, string> = { none: '', swap: '换', cover: '顶', substitute: '代' }

const weeks = computed(() => {
  const first = dayjs(props.month + '-01')
  const start = first.startOf('week')
  const days = Array.from({ length: 42 }, (_, i) => start.add(i, 'day'))
  const groups: dayjs.Dayjs[][] = []
  for (let i = 0; i < 42; i += 7) groups.push(days.slice(i, i + 7))
  return groups
})

function itemsOf(day: dayjs.Dayjs): RosterItem[] {
  return props.items.filter((i) => i.duty_date === day.format('YYYY-MM-DD'))
}

function chipClass(item: RosterItem): Record<string, boolean> {
  return {
    mine: item.actual_person_id === props.myId,
    selected: props.selectedId === item.id,
    pending: item.status === 'leave_pending',
    conflict: item.status === 'conflict',
  }
}
</script>

<template>
  <div class="calendar">
    <div class="weekday" v-for="w in ['日', '一', '二', '三', '四', '五', '六']" :key="w">{{ w }}</div>
    <template v-for="(week, wi) in weeks" :key="wi">
      <div v-for="day in week" :key="day.format('YYYY-MM-DD')" class="cell"
           :class="{ outside: day.month() !== dayjs(month + '-01').month(), today: day.isSame(dayjs(), 'day') }">
        <div class="date">{{ day.date() }}</div>
        <div v-for="item in itemsOf(day)" :key="item.id" class="chip" :class="chipClass(item)"
             :title="`${item.shift_name} ${item.start_time}-${item.end_time}`" @click="emit('pick', item)">
          <span class="name">{{ item.shift_name }}</span>
          <span v-if="item.mark !== 'none'" class="mark">{{ markLabel[item.mark] }}</span>
          <span v-if="item.status === 'leave_pending'" class="mark">假</span>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }
.weekday { text-align: center; color: #909399; font-size: 12px; padding: 4px 0; }
.cell { min-height: 92px; background: #fff; border: 1px solid #ebeef5; border-radius: 6px; padding: 4px; }
.cell.outside { opacity: 0.45; }
.cell.today { border-color: #409eff; }
.date { font-size: 12px; color: #909399; margin-bottom: 2px; }
.chip { display: flex; align-items: center; gap: 2px; font-size: 11px; line-height: 18px; padding: 0 4px; margin-bottom: 2px; border-radius: 4px; background: #ecf5ff; color: #409eff; cursor: pointer; overflow: hidden; }
.chip.mine { background: #f0f9eb; color: #67c23a; }
.chip.selected { outline: 2px solid #e6a23c; }
.chip.pending { background: #fef0f0; color: #f56c6c; }
.chip.conflict { background: #fdf6ec; color: #e6a23c; }
.name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mark { font-size: 10px; }
@media (max-width: 768px) {
  .cell { min-height: 64px; }
  .chip { font-size: 10px; }
}
</style>
```

- [ ] **Step 2: 写页面（含发起换班与冲突面板）**

`web/src/views/RosterView.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'
import RosterCalendar from '@/components/RosterCalendar.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const month = ref(dayjs().format('YYYY-MM'))
const view = ref<'month' | 'week'>('month')
const weekStart = ref(dayjs().startOf('week'))
const items = ref<RosterItem[]>([])
const conflicts = ref<RosterItem[]>([])
const loading = ref(false)
const selected = ref<RosterItem | null>(null)

const myId = computed(() => auth.user?.id ?? 0)
const weekDays = computed(() =>
  Array.from({ length: 7 }, (_, i) => weekStart.value.add(i, 'day')),
)
const weekRows = computed(() =>
  weekDays.value.map((day) => ({
    day,
    items: items.value.filter((i) => i.duty_date === day.format('YYYY-MM-DD')),
  })),
)

async function load(): Promise<void> {
  loading.value = true
  try {
    const start = view.value === 'week'
      ? weekStart.value.format('YYYY-MM-DD')
      : dayjs(month.value + '-01').startOf('week').format('YYYY-MM-DD')
    const end = view.value === 'week'
      ? weekStart.value.add(6, 'day').format('YYYY-MM-DD')
      : dayjs(month.value + '-01').endOf('month').endOf('week').format('YYYY-MM-DD')
    items.value = await api.roster(start, end)
    if (auth.isDirector) conflicts.value = await api.rosterConflicts()
  } finally {
    loading.value = false
  }
}

function moveWeek(step: number): void {
  weekStart.value = weekStart.value.add(step, 'week')
  load()
}

function switchView(): void {
  if (view.value === 'month') month.value = weekStart.value.format('YYYY-MM')
  else weekStart.value = dayjs(month.value + '-01').startOf('week')
  load()
}

async function pick(item: RosterItem): Promise<void> {
  if (item.duty_date < dayjs().format('YYYY-MM-DD')) return
  if (item.actual_person_id === myId.value) {
    selected.value = selected.value?.id === item.id ? null : item
    if (selected.value) ElMessage.info('已选中你的班次，请再点击对方班次发起换班')
    return
  }
  if (!selected.value) {
    ElMessage.info('请先选择自己的一个班次')
    return
  }
  const mine = selected.value
  try {
    await ElMessageBox.confirm(
      `将你的「${mine.duty_date} ${mine.shift_name}」与对方的「${item.duty_date} ${item.shift_name}」互换？`,
      '发起换班',
    )
    await api.createSwap(item.actual_person_id, [
      { initiator_shift_id: mine.id, target_shift_id: item.id },
    ])
    ElMessage.success('换班申请已发送，等待对方确认')
    selected.value = null
  } catch (e) {
    if (e !== 'cancel') return
  }
}

async function resolveConflict(item: RosterItem, action: 'keep' | 'apply'): Promise<void> {
  await api.resolveConflict(item.id, action)
  ElMessage.success('已处理')
  await load()
}

async function extend(): Promise<void> {
  await api.extendRoster()
  ElMessage.success('已续展未来 90 天排班')
  await load()
}

watch(month, load)
onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <div class="switcher">
        <el-radio-group v-model="view" @change="switchView">
          <el-radio-button value="month">月历</el-radio-button>
          <el-radio-button value="week">周历</el-radio-button>
        </el-radio-group>
        <el-date-picker v-if="view === 'month'" v-model="month" type="month" value-format="YYYY-MM" :clearable="false" @change="load" />
        <div v-else class="week-nav">
          <el-button size="small" @click="moveWeek(-1)">上一周</el-button>
          <span>{{ weekStart.format('MM-DD') }} ~ {{ weekStart.add(6, 'day').format('MM-DD') }}</span>
          <el-button size="small" @click="moveWeek(1)">下一周</el-button>
        </div>
      </div>
      <div>
        <el-button v-if="auth.isDirector" @click="extend">续展 90 天</el-button>
      </div>
    </div>

    <el-alert v-if="selected" :closable="false" type="warning" show-icon
              :title="`已选中：${selected.duty_date} ${selected.shift_name}，点击对方班次完成换班配对`" />

    <RosterCalendar v-if="view === 'month'" :month="month" :items="items" :my-id="myId" :selected-id="selected?.id ?? null" @pick="pick" />

    <div v-else class="week-list">
      <el-card v-for="row in weekRows" :key="row.day.format('YYYY-MM-DD')" class="week-day">
        <div class="week-head">
          <b>{{ row.day.format('MM-DD') }} 周{{ ['日', '一', '二', '三', '四', '五', '六'][row.day.day()] }}</b>
        </div>
        <div v-for="item in row.items" :key="item.id" class="week-item"
             :class="{ mine: item.actual_person_id === myId, picked: selected?.id === item.id }"
             @click="pick(item)">
          <span>{{ item.shift_name }} {{ item.start_time }}-{{ item.end_time }}</span>
          <span v-if="item.mark !== 'none'" class="tag">{{ { swap: '换', cover: '顶', substitute: '代' }[item.mark] }}</span>
          <span v-if="item.status === 'leave_pending'" class="tag danger">请假中</span>
        </div>
        <div v-if="!row.items.length" class="hint">无排班</div>
      </el-card>
    </div>

    <el-card v-if="auth.isDirector && conflicts.length" style="margin-top: 12px">
      <template #header>冲突待处理（{{ conflicts.length }}）</template>
      <el-table :data="conflicts" size="small">
        <el-table-column prop="duty_date" label="日期" width="110" />
        <el-table-column prop="shift_name" label="班次" width="100" />
        <el-table-column prop="conflict_reason" label="原因" />
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button text type="primary" @click="resolveConflict(row, 'keep')">保留</el-button>
            <el-button text type="warning" @click="resolveConflict(row, 'apply')">按模板</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>
```

<style scoped>
.switcher { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.week-nav { display: flex; align-items: center; gap: 8px; }
.week-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.week-head { margin-bottom: 6px; }
.week-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 8px; margin-bottom: 4px; border-radius: 6px; background: #ecf5ff; color: #409eff; cursor: pointer; font-size: 12px; }
.week-item.mine { background: #f0f9eb; color: #67c23a; }
.week-item.picked { outline: 2px solid #e6a23c; }
.tag { background: #fdf6ec; color: #e6a23c; border-radius: 4px; padding: 0 4px; font-size: 11px; }
.tag.danger { background: #fef0f0; color: #f56c6c; }
.hint { color: #909399; font-size: 12px; }
</style>
```

- [ ] **Step 3: 构建并手动验证**

Run: `npm run build`。验证：月历显示班次、可翻月；切「周历」可翻周并以列表查看 7 天班次；点本人班次高亮；点他人班次弹确认并发起换班；冲突面板可保留/按模板。

- [ ] **Step 4: Commit**

```bash
git add web/src/views/RosterView.vue web/src/components/RosterCalendar.vue && git commit -m "feat(web): roster calendar with swap initiation and conflict panel"
```

---

## Task 5: 请假（周历选班 / 日期范围）与我的请假

**Files:**
- Create: `web/src/components/LeaveDialog.vue`
- Create: `web/src/views/LeavesView.vue`

- [ ] **Step 1: 写请假弹窗**

`web/src/components/LeaveDialog.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { api } from '@/api/endpoints'
import type { LeaveOption } from '@/api/types'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void
  (e: 'created'): void
}>()

const mode = ref<'week' | 'range'>('week')
const weekStart = ref(dayjs().startOf('week'))
const available = ref<LeaveOption[]>([])
const skipped = ref<LeaveOption[]>([])
const checked = ref<number[]>([])
const range = ref<[string, string] | null>(null)
const form = ref({ leave_type: '事假', reason: '' })
const loading = ref(false)

const weekLabel = computed(() => `${weekStart.value.format('MM-DD')} ~ ${weekStart.value.add(6, 'day').format('MM-DD')}`)

const leaveTypes = ['事假', '病假', '年假', '调休', '其他']

function visible(v: boolean): void {
  emit('update:modelValue', v)
}

async function loadWeek(): Promise<void> {
  const from = weekStart.value.format('YYYY-MM-DD')
  const to = weekStart.value.add(6, 'day').format('YYYY-MM-DD')
  const data = await api.leaveOptions(from, to)
  available.value = data.available
  skipped.value = data.skipped
  checked.value = data.available.map((o) => o.duty_shift_id)
}

async function prevWeek(): Promise<void> {
  weekStart.value = weekStart.value.subtract(7, 'day')
  await loadWeek()
}

async function nextWeek(): Promise<void> {
  weekStart.value = weekStart.value.add(7, 'day')
  await loadWeek()
}

async function selectRange(): Promise<void> {
  if (!range.value) return
  const data = await api.leaveOptions(range.value[0], range.value[1])
  available.value = data.available
  skipped.value = data.skipped
  checked.value = data.available.map((o) => o.duty_shift_id)
}

function selectAll(): void {
  checked.value = available.value.map((o) => o.duty_shift_id)
}

function clearAll(): void {
  checked.value = []
}

async function submit(): Promise<void> {
  if (!form.value.reason.trim()) {
    ElMessage.warning('请填写请假原因')
    return
  }
  loading.value = true
  try {
    if (mode.value === 'week') {
      if (!checked.value.length) {
        ElMessage.warning('请勾选至少一个班次')
        return
      }
      await api.createLeave({ leave_type: form.value.leave_type, reason: form.value.reason, shift_ids: checked.value })
    } else {
      if (!range.value) {
        ElMessage.warning('请选择日期范围')
        return
      }
      await api.createLeave({
        leave_type: form.value.leave_type, reason: form.value.reason,
        date_from: range.value[0], date_to: range.value[1],
      })
    }
    ElMessage.success('请假已提交，等待主任审批')
    visible(false)
    emit('created')
  } finally {
    loading.value = false
  }
}

watch(() => props.modelValue, async (open) => {
  if (open) {
    weekStart.value = dayjs().startOf('week')
    await loadWeek()
  }
})
</script>

<template>
  <el-dialog :model-value="modelValue" title="发起请假" width="640px" @update:model-value="visible">
    <el-form label-width="80px">
      <el-form-item label="请假类型">
        <el-select v-model="form.leave_type" style="width: 180px">
          <el-option v-for="t in leaveTypes" :key="t" :label="t" :value="t" />
        </el-select>
      </el-form-item>
      <el-form-item label="选择方式">
        <el-radio-group v-model="mode">
          <el-radio-button value="week">按周选班</el-radio-button>
          <el-radio-button value="range">按日期范围</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <template v-if="mode === 'week'">
        <el-form-item label="选择周">
          <div class="week-nav">
            <el-button size="small" @click="prevWeek">上一周</el-button>
            <span>{{ weekLabel }}</span>
            <el-button size="small" @click="nextWeek">下一周</el-button>
            <el-button size="small" @click="selectAll">全选</el-button>
            <el-button size="small" @click="clearAll">清空</el-button>
          </div>
        </el-form-item>
        <el-form-item label="本周班次">
          <el-checkbox-group v-model="checked" class="shift-grid">
            <el-checkbox v-for="o in available" :key="o.duty_shift_id" :value="o.duty_shift_id">
              {{ o.duty_date }} {{ o.shift_name }} {{ o.start_time }}-{{ o.end_time }}
            </el-checkbox>
          </el-checkbox-group>
          <div v-if="!available.length" class="hint">本周无可请假班次</div>
        </el-form-item>
        <el-form-item v-if="skipped.length" label="已跳过">
          <div v-for="s in skipped" :key="s.duty_shift_id" class="skip">
            {{ s.duty_date }} {{ s.shift_name }}：{{ s.reason }}
          </div>
        </el-form-item>
      </template>

      <template v-else>
        <el-form-item label="日期范围">
          <el-date-picker v-model="range" type="daterange" value-format="YYYY-MM-DD"
                          start-placeholder="开始日期" end-placeholder="结束日期" @change="selectRange" />
        </el-form-item>
        <el-form-item label="将请假">
          <div v-for="o in available" :key="o.duty_shift_id" class="hint">
            {{ o.duty_date }} {{ o.shift_name }} {{ o.start_time }}-{{ o.end_time }}
          </div>
          <div v-if="range && !available.length" class="hint">范围内无可请假班次</div>
          <div v-for="s in skipped" :key="s.duty_shift_id" class="skip">
            {{ s.duty_date }} {{ s.shift_name }}：{{ s.reason }}
          </div>
        </el-form-item>
      </template>

      <el-form-item label="请假原因">
        <el-input v-model="form.reason" type="textarea" :rows="3" maxlength="200" show-word-limit />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible(false)">取消</el-button>
      <el-button type="primary" :loading="loading" @click="submit">提交</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.week-nav { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.shift-grid { display: flex; flex-direction: column; gap: 4px; }
.skip { color: #e6a23c; font-size: 12px; }
.hint { color: #909399; font-size: 13px; }
</style>
```

- [ ] **Step 2: 写我的请假页**

`web/src/views/LeavesView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { LeaveOut } from '@/api/types'
import LeaveDialog from '@/components/LeaveDialog.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref<LeaveOut[]>([])
const dialog = ref(false)
const loading = ref(false)

const statusLabel: Record<string, string> = {
  pending: '待审批', awaiting_coverage: '待顶班', approved: '已生效',
  rejected: '已驳回', withdrawn: '已撤回', voided: '已作废',
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

async function withdraw(row: LeaveOut): Promise<void> {
  await api.withdrawLeave(row.id)
  ElMessage.success('已提交撤回')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <h3>我的请假</h3>
      <el-button v-if="auth.user?.role === 'operator'" type="primary" @click="dialog = true">发起请假</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="date_from" label="开始" width="110" />
      <el-table-column prop="date_to" label="结束" width="110" />
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column label="班次">
        <template #default="{ row }">
          {{ row.items.map((i: { duty_date: string; shift_name: string }) => `${i.duty_date} ${i.shift_name}`).join('、') }}
        </template>
      </el-table-column>
      <el-table-column prop="reason" label="原因" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'approved' ? 'success' : row.status === 'rejected' ? 'danger' : 'warning'">
            {{ statusLabel[row.status] ?? row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="['pending', 'awaiting_coverage', 'approved'].includes(row.status) && row.person_id === auth.user?.id"
                     text type="primary" @click="withdraw(row)">撤回</el-button>
        </template>
      </el-table-column>
    </el-table>

    <LeaveDialog v-model="dialog" @created="load" />
  </div>
</template>
```

- [ ] **Step 3: 构建并提交**

Run: `npm run build`。

```bash
git add web/src/components/LeaveDialog.vue web/src/views/LeavesView.vue && git commit -m "feat(web): leave request by week or date range"
```

---

## Task 6: 审批与顶班（主任）

**Files:**
- Create: `web/src/views/ApprovalView.vue`

- [ ] **Step 1: 写页面**

`web/src/views/ApprovalView.vue`
```vue
<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { CoverageOut, LeaveOut, ShiftCandidates } from '@/api/types'

const leaves = ref<LeaveOut[]>([])
const active = ref<LeaveOut | null>(null)
const candidates = ref<ShiftCandidates[]>([])
const coverages = ref<CoverageOut[]>([])
const chosen = ref<Record<number, number | null>>({})
const loading = ref(false)

async function load(): Promise<void> {
  loading.value = true
  try {
    leaves.value = await api.myLeaves()
  } finally {
    loading.value = false
  }
}

async function open(leave: LeaveOut): Promise<void> {
  active.value = leave
  chosen.value = {}
  candidates.value = await api.coverageCandidates(leave.id)
  coverages.value = await api.leaveCoverages(leave.id)
}

async function assign(): Promise<void> {
  if (!active.value) return
  const assignments = Object.entries(chosen.value)
    .filter(([, personId]) => personId !== null)
    .map(([shiftId, personId]) => ({ duty_shift_id: Number(shiftId), assignee_id: personId as number }))
  if (!assignments.length) {
    ElMessage.warning('请先为班次选择顶班人')
    return
  }
  const result = await api.batchAssign(active.value.id, assignments)
  if (result.failed.length) {
    ElMessage.warning(`部分失败：${result.failed.map((f) => f.reason).join('；')}`)
  } else {
    ElMessage.success('顶班任务已下发，等待确认')
  }
  await load()
  await open(active.value)
}

async function reject(leave: LeaveOut): Promise<void> {
  await ElMessageBox.confirm('确认驳回该请假？', '驳回请假')
  await api.rejectLeave(leave.id)
  ElMessage.success('已驳回')
  await load()
}

async function voidLeave(leave: LeaveOut): Promise<void> {
  await ElMessageBox.confirm('作废后未开始班次将回退，确认操作？', '作废请假')
  await api.voidLeave(leave.id)
  ElMessage.success('已作废')
  await load()
}

async function force(coverageId: number): Promise<void> {
  await api.forceCoverage(coverageId)
  ElMessage.success('已强制生效')
  await open(active.value!)
}

async function revoke(coverageId: number): Promise<void> {
  await api.revokeCoverage(coverageId)
  ElMessage.success('已撤销顶班')
  await open(active.value!)
}

onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title"><h3>审批与顶班</h3></div>
    <el-table :data="leaves">
      <el-table-column prop="id" label="单号" width="70" />
      <el-table-column prop="date_from" label="开始" width="110" />
      <el-table-column prop="date_to" label="结束" width="110" />
      <el-table-column prop="leave_type" label="类型" width="90" />
      <el-table-column prop="reason" label="原因" />
      <el-table-column prop="status" label="状态" width="110" />
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <el-button v-if="row.status === 'pending'" text type="danger" @click="reject(row)">驳回</el-button>
          <el-button text type="primary" @click="open(row)">顶班指派</el-button>
          <el-button v-if="['awaiting_coverage', 'approved'].includes(row.status)"
                     text type="warning" @click="voidLeave(row)">作废</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer :model-value="!!active" :title="`顶班指派 · 请假单 #${active?.id}`" size="620px"
               @update:model-value="active = null">
      <div v-for="shift in candidates" :key="shift.duty_shift_id" class="shift-block">
        <div class="shift-head">
          <b>{{ shift.duty_date }} {{ shift.shift_name }}</b>
          <el-select v-model="chosen[shift.duty_shift_id]" placeholder="选择顶班人" size="small" style="width: 200px">
            <el-option v-for="c in shift.candidates" :key="c.person_id"
                       :label="`${c.name}（30天顶班${c.coverage_30d}次${c.conflict ? '，冲突' : ''}${c.holiday ? '，节假日' : ''}）`"
                       :value="c.person_id" :disabled="c.conflict" />
          </el-select>
        </div>
      </div>
      <el-empty v-if="!candidates.length" description="没有待指派的班次" />
      <div class="drawer-footer">
        <el-button type="primary" @click="assign">批量指派</el-button>
      </div>

      <el-divider>已下发的顶班任务</el-divider>
      <el-table :data="coverages" size="small">
        <el-table-column prop="id" label="#" width="60" />
        <el-table-column prop="duty_shift_id" label="班次" width="80" />
        <el-table-column prop="assignee_id" label="顶班人" width="90" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column label="操作">
          <template #default="{ row }">
            <el-button v-if="row.status === 'pending'" text type="warning" @click="force(row.id)">强制生效</el-button>
            <el-button v-if="row.status === 'effective'" text type="danger" @click="revoke(row.id)">撤销</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>

<style scoped>
.shift-block { border-bottom: 1px dashed #ebeef5; padding: 10px 0; }
.shift-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.drawer-footer { margin-top: 16px; text-align: right; }
</style>
```

- [ ] **Step 2: 构建并手动验证**

Run: `npm run build`。以主任登录：待审批请假可见；打开抽屉候选按冲突/30 天顶班次数排序；批量指派成功；驳回与作废可用。

- [ ] **Step 3: Commit**

```bash
git add web/src/views/ApprovalView.vue && git commit -m "feat(web): director approval and coverage assignment"
```

---

## Task 7: 变更中心（换班/代班确认与取消）

**Files:**
- Create: `web/src/views/ChangesView.vue`

- [ ] **Step 1: 写页面**

`web/src/views/ChangesView.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { RosterItem, SubstituteOut, SwapOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const swaps = ref<SwapOut[]>([])
const substitutes = ref<SubstituteOut[]>([])
const myShifts = ref<RosterItem[]>([])
const form = ref<{ substitute_id: number | null; duty_shift_id: number | null }>({ substitute_id: null, duty_shift_id: null })
const tab = ref('pending')

const myId = computed(() => auth.user?.id ?? 0)

const pendingSwaps = computed(() => swaps.value.filter((s) => s.status === 'pending' && s.target_id === myId.value))
const otherSwaps = computed(() => swaps.value.filter((s) => s.target_id !== myId.value))
const pendingSubs = computed(() => substitutes.value.filter((s) => s.status === 'pending' && s.substitute_id === myId.value))
const otherSubs = computed(() => substitutes.value.filter((s) => s.substitute_id !== myId.value))

async function load(): Promise<void> {
  swaps.value = await api.swaps()
  substitutes.value = await api.substitutes()
  const from = dayjs().format('YYYY-MM-DD')
  const to = dayjs().add(60, 'day').format('YYYY-MM-DD')
  myShifts.value = (await api.roster(from, to)).filter((r) => r.actual_person_id === myId.value)
}

async function confirmSwap(id: number): Promise<void> {
  await api.confirmSwap(id)
  ElMessage.success('换班已生效')
  await load()
}

async function rejectSwap(id: number): Promise<void> {
  await api.rejectSwap(id)
  ElMessage.success('已拒绝')
  await load()
}

async function cancelSwap(id: number): Promise<void> {
  await api.cancelSwap(id)
  ElMessage.success('已取消')
  await load()
}

async function directorReject(id: number): Promise<void> {
  await api.directorRejectSwap(id)
  ElMessage.success('已驳回')
  await load()
}

async function confirmSub(id: number): Promise<void> {
  await api.confirmSubstitute(id)
  ElMessage.success('代班已生效')
  await load()
}

async function rejectSub(id: number): Promise<void> {
  await api.rejectSubstitute(id)
  ElMessage.success('已拒绝')
  await load()
}

async function createSub(): Promise<void> {
  if (!form.value.substitute_id || !form.value.duty_shift_id) {
    ElMessage.warning('请选择代班人与班次')
    return
  }
  await api.createSubstitute(form.value.substitute_id, form.value.duty_shift_id)
  ElMessage.success('代班申请已发送')
  form.value = { substitute_id: null, duty_shift_id: null }
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <el-tabs v-model="tab">
      <el-tab-pane label="待我确认" name="pending">
        <el-card v-if="pendingSwaps.length" header="换班待确认">
          <div v-for="s in pendingSwaps" :key="s.id" class="row">
            <span>换班 #{{ s.id }}（发起人 #{{ s.initiator_id }}）</span>
            <div>
              <el-button size="small" type="primary" @click="confirmSwap(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSwap(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
        <el-card v-if="pendingSubs.length" header="代班待确认" style="margin-top: 12px">
          <div v-for="s in pendingSubs" :key="s.id" class="row">
            <span>代班 #{{ s.id }}（班次 #{{ s.duty_shift_id }}）</span>
            <div>
              <el-button size="small" type="primary" @click="confirmSub(s.id)">确认</el-button>
              <el-button size="small" @click="rejectSub(s.id)">拒绝</el-button>
            </div>
          </div>
        </el-card>
        <el-empty v-if="!pendingSwaps.length && !pendingSubs.length" description="暂无待确认事项" />
      </el-tab-pane>

      <el-tab-pane label="我的申请" name="mine">
        <el-card header="我发起的换班">
          <div v-for="s in otherSwaps" :key="s.id" class="row">
            <span>换班 #{{ s.id }} · {{ s.status }}</span>
            <div>
              <el-button v-if="s.status === 'pending' || s.initiator_id === myId" size="small" @click="cancelSwap(s.id)">取消</el-button>
              <el-button v-if="auth.isDirector && s.status === 'pending'" size="small" type="danger" @click="directorReject(s.id)">驳回</el-button>
            </div>
          </div>
          <el-empty v-if="!otherSwaps.length" description="暂无换班申请" />
        </el-card>
        <el-card header="发起代班" style="margin-top: 12px">
          <el-form inline>
            <el-form-item label="我的班次">
              <el-select v-model="form.duty_shift_id" placeholder="选择班次" style="width: 220px">
                <el-option v-for="s in myShifts" :key="s.id" :value="s.id"
                           :label="`${s.duty_date} ${s.shift_name}`" />
              </el-select>
            </el-form-item>
            <el-form-item label="代班人ID">
              <el-input-number v-model="form.substitute_id" :min="1" controls-position="right" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="createSub">提交</el-button>
            </el-form-item>
          </el-form>
          <div class="hint">可从「值班日志 / 排班日历」确认同事工号后填写人员 ID。</div>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.row { display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.hint { color: #909399; font-size: 12px; }
</style>
```

- [ ] **Step 2: 构建并提交**

Run: `npm run build`。

```bash
git add web/src/views/ChangesView.vue && git commit -m "feat(web): change center for swap and substitute"
```

---

## Task 8: 值班日志

**Files:**
- Create: `web/src/views/DutyLogsView.vue`

- [ ] **Step 1: 写页面**

`web/src/views/DutyLogsView.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { DutyLogOut, RosterItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const logs = ref<DutyLogOut[]>([])
const todayShifts = ref<RosterItem[]>([])
const safeDays = ref(0)
const dialog = ref(false)
const editingId = ref<number | null>(null)
const form = ref({
  duty_shift_id: 0, conclusion: 'normal' as 'normal' | 'abnormal',
  equipment_status: '', issues_handling: '', handover: '', remark: '', has_broadcast_incident: false,
})

async function load(): Promise<void> {
  logs.value = await api.dutyLogs({ room_id: auth.user?.roomId ?? undefined })
  const today = dayjs().format('YYYY-MM-DD')
  todayShifts.value = (await api.roster(today, today)).filter(
    (r) => r.actual_person_id === auth.user?.id || auth.isDirector,
  )
  const sd = await api.safeDays()
  safeDays.value = sd.safe_days
}

function openCreate(shiftId: number): void {
  editingId.value = null
  form.value = {
    duty_shift_id: shiftId, conclusion: 'normal', equipment_status: '',
    issues_handling: '', handover: '', remark: '', has_broadcast_incident: false,
  }
  dialog.value = true
}

function openEdit(log: DutyLogOut): void {
  editingId.value = log.id
  form.value = {
    duty_shift_id: log.duty_shift_id, conclusion: log.conclusion,
    equipment_status: log.equipment_status ?? '', issues_handling: log.issues_handling ?? '',
    handover: log.handover ?? '', remark: log.remark ?? '', has_broadcast_incident: log.has_broadcast_incident,
  }
  dialog.value = true
}

async function submit(): Promise<void> {
  if (editingId.value) {
    await api.updateDutyLog(editingId.value, {
      conclusion: form.value.conclusion, equipment_status: form.value.equipment_status,
      issues_handling: form.value.issues_handling, handover: form.value.handover,
      remark: form.value.remark, has_broadcast_incident: form.value.has_broadcast_incident,
    })
  } else {
    await api.createDutyLog({ ...form.value })
  }
  ElMessage.success('日志已保存')
  dialog.value = false
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>值班日志</h3>
      <el-tag type="success">安全播出 {{ safeDays }} 天</el-tag>
    </div>

    <el-card v-if="todayShifts.length" header="今日可填写班次" style="margin-bottom: 12px">
      <div v-for="s in todayShifts" :key="s.id" class="row">
        <span>{{ s.shift_name }} {{ s.start_time }}-{{ s.end_time }}</span>
        <el-button size="small" type="primary" @click="openCreate(s.id)">填写日志</el-button>
      </div>
    </el-card>

    <el-table :data="logs">
      <el-table-column prop="duty_date" label="日期" width="110" />
      <el-table-column prop="shift_name" label="班次" width="100" />
      <el-table-column prop="author_name" label="填写人" width="100" />
      <el-table-column label="结论" width="90">
        <template #default="{ row }">
          <el-tag :type="row.conclusion === 'normal' ? 'success' : 'danger'">
            {{ row.conclusion === 'normal' ? '正常' : '异常' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="安播事故" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.has_broadcast_incident" type="danger">有</el-tag>
          <span v-else>无</span>
        </template>
      </el-table-column>
      <el-table-column prop="handover" label="交接事项" show-overflow-tooltip />
      <el-table-column label="操作" width="90">
        <template #default="{ row }">
          <el-button v-if="row.editable" text type="primary" @click="openEdit(row)">编辑</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editingId ? '编辑日志' : '填写日志'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="结论">
          <el-radio-group v-model="form.conclusion">
            <el-radio value="normal">正常</el-radio>
            <el-radio value="abnormal">异常</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="设备状况">
          <el-input v-model="form.equipment_status" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="问题处理">
          <el-input v-model="form.issues_handling" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="交接事项">
          <el-input v-model="form.handover" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="安播事故">
          <el-switch v-model="form.has_broadcast_incident" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.row { display: flex; align-items: center; justify-content: space-between; padding: 6px 0; }
</style>
```

- [ ] **Step 2: 构建并提交**

Run: `npm run build`。

```bash
git add web/src/views/DutyLogsView.vue && git commit -m "feat(web): duty log filling and safe days banner"
```

---

## Task 9: 考勤统计

**Files:**
- Create: `web/src/views/AttendanceView.vue`

- [ ] **Step 1: 写页面**

`web/src/views/AttendanceView.vue`
```vue
<script setup lang="ts">
import dayjs from 'dayjs'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { AttendanceOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const month = ref(dayjs().format('YYYY-MM'))
const data = ref<AttendanceOut | null>(null)
const loading = ref(false)
const rooms = ref<{ id: number; name: string }[]>([])
const roomId = ref<number | undefined>(undefined)
const detail = ref<{ name: string; items: { duty_date: string; shift_name: string; kind: string }[] } | null>(null)

const kindLabel: Record<string, string> = { duty: '值班', cover: '顶班', substitute: '代班', leave: '请假' }

async function load(): Promise<void> {
  loading.value = true
  try {
    const [year, m] = month.value.split('-').map(Number)
    data.value = await api.attendanceMonthly(year, m, roomId.value)
  } finally {
    loading.value = false
  }
}

async function openDetail(personId: number, name: string): Promise<void> {
  const [year, m] = month.value.split('-').map(Number)
  const res = await api.attendancePerson(personId, year, m)
  detail.value = { name, items: res.items }
}

onMounted(async () => {
  if (auth.isAdmin) {
    rooms.value = await api.rooms()
    roomId.value = rooms.value[0]?.id
  }
  await load()
})
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-title">
      <h3>月度考勤</h3>
      <div>
        <el-select v-if="auth.isAdmin" v-model="roomId" placeholder="选择机房" style="width: 160px; margin-right: 8px" @change="load">
          <el-option v-for="r in rooms" :key="r.id" :label="r.name" :value="r.id" />
        </el-select>
        <el-date-picker v-model="month" type="month" value-format="YYYY-MM" :clearable="false" @change="load" />
      </div>
    </div>

    <el-table :data="data?.rows ?? []" border size="small">
      <el-table-column prop="name" label="姓名" width="100" fixed />
      <el-table-column prop="role" label="角色" width="90" />
      <el-table-column v-for="col in data?.columns ?? []" :key="col.id" :label="col.name" width="80" align="center">
        <template #default="{ row }">{{ row.duty_counts[String(col.id)] ?? 0 }}</template>
      </el-table-column>
      <el-table-column prop="total_duty" label="值班合计" width="90" align="center" />
      <el-table-column prop="leave_count" label="请假" width="70" align="center" />
      <el-table-column prop="cover_count" label="顶班" width="70" align="center" />
      <el-table-column prop="substitute_count" label="代班" width="70" align="center" />
      <el-table-column label="明细" width="80">
        <template #default="{ row }">
          <el-button text type="primary" @click="openDetail(row.person_id, row.name)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer :model-value="!!detail" :title="`${detail?.name} · 考勤明细`" size="480px" @update:model-value="detail = null">
      <el-table :data="detail?.items ?? []" size="small">
        <el-table-column prop="duty_date" label="日期" width="110" />
        <el-table-column prop="shift_name" label="班次" />
        <el-table-column label="类型">
          <template #default="{ row }">{{ kindLabel[row.kind] ?? row.kind }}</template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>
```

- [ ] **Step 2: 构建并提交**

Run: `npm run build`。

```bash
git add web/src/views/AttendanceView.vue && git commit -m "feat(web): monthly attendance table with person detail"
```

---

## Task 10: 消息中心与个人中心（小程序绑定码）

**Files:**
- Create: `web/src/views/MessagesView.vue`
- Create: `web/src/views/ProfileView.vue`

- [ ] **Step 1: 写消息中心**

`web/src/views/MessagesView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import type { MessageOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const rows = ref<MessageOut[]>([])
const unreadOnly = ref(false)

async function load(): Promise<void> {
  rows.value = await api.messages(unreadOnly.value)
}

function jump(row: MessageOut): void {
  if (row.ref_type === 'leave') {
    router.push(auth.isDirector ? '/approval' : '/leaves')
  } else if (['swap', 'substitute', 'coverage'].includes(row.ref_type ?? '')) {
    router.push('/changes')
  }
}

async function read(row: MessageOut): Promise<void> {
  if (!row.is_read) {
    await api.readMessage(row.id)
    await load()
  }
  jump(row)
}

async function readAll(): Promise<void> {
  await api.readAllMessages()
  ElMessage.success('已全部标为已读')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>消息中心</h3>
      <div>
        <el-switch v-model="unreadOnly" active-text="仅未读" @change="load" />
        <el-button style="margin-left: 12px" @click="readAll">全部已读</el-button>
      </div>
    </div>
    <el-card v-for="m in rows" :key="m.id" class="msg" :class="{ unread: !m.is_read }" @click="read(m)">
      <div class="head">
        <b>{{ m.title }}</b>
        <span>{{ new Date(m.created_at).toLocaleString() }}</span>
      </div>
      <div class="body">{{ m.content }}</div>
    </el-card>
    <el-empty v-if="!rows.length" description="暂无消息" />
  </div>
</template>

<style scoped>
.msg { margin-bottom: 10px; cursor: pointer; }
.msg.unread { border-left: 3px solid #409eff; }
.head { display: flex; justify-content: space-between; font-size: 14px; }
.head span { color: #909399; font-size: 12px; }
.body { color: #606266; font-size: 13px; margin-top: 6px; }
</style>
```

- [ ] **Step 2: 写个人中心**

`web/src/views/ProfileView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { ref } from 'vue'

import http from '@/api/client'
import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const code = ref('')
const expiresAt = ref('')
const pwd = ref({ old_password: '', new_password: '' })
const changing = ref(false)

async function genCode(): Promise<void> {
  const data = await api.bindCode()
  code.value = data.code
  expiresAt.value = new Date(data.expires_at).toLocaleTimeString()
  ElMessage.success('绑定码已生成，5 分钟内有效')
}

async function changePassword(): Promise<void> {
  if (pwd.value.new_password.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  changing.value = true
  try {
    await http.post('/auth/change-password', pwd.value)
    ElMessage.success('密码已修改')
    pwd.value = { old_password: '', new_password: '' }
  } finally {
    changing.value = false
  }
}
</script>

<template>
  <div class="page">
    <el-card header="账号信息" style="max-width: 520px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="账号">{{ auth.user?.username }}</el-descriptions-item>
        <el-descriptions-item label="角色">{{ auth.user?.role }}</el-descriptions-item>
        <el-descriptions-item label="机房 ID">{{ auth.user?.roomId ?? '全站' }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card header="修改密码" style="max-width: 520px; margin-top: 12px">
      <el-form label-width="90px">
        <el-form-item label="原密码">
          <el-input v-model="pwd.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="pwd.new_password" type="password" show-password />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="changing" @click="changePassword">保存</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card header="绑定微信小程序" style="max-width: 520px; margin-top: 12px">
      <p class="hint">生成 6 位绑定码后，在小程序「我的 → 绑定」中输入即可免密登录。</p>
      <el-button type="primary" @click="genCode">生成绑定码</el-button>
      <div v-if="code" class="code">
        <span class="digits">{{ code }}</span>
        <span class="hint">有效期至 {{ expiresAt }}</span>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.hint { color: #909399; font-size: 13px; }
.code { margin-top: 12px; display: flex; align-items: center; gap: 12px; }
.digits { font-size: 28px; letter-spacing: 6px; font-weight: 700; color: #409eff; }
</style>
```

- [ ] **Step 3: 构建并提交**

Run: `npm run build`。

```bash
git add web/src/views/MessagesView.vue web/src/views/ProfileView.vue && git commit -m "feat(web): message center and miniapp bind code"
```

---

## Task 11: 管理页（人员 / 班次 / 模板 / 审计 / 系统）

**Files:**
- Create: `web/src/views/admin/PersonsView.vue`
- Create: `web/src/views/admin/ShiftsView.vue`
- Create: `web/src/views/admin/TemplatesView.vue`
- Create: `web/src/views/admin/AuditView.vue`
- Create: `web/src/views/admin/SystemView.vue`

- [ ] **Step 1: 人员管理**

`web/src/views/admin/PersonsView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const rows = ref<PersonOut[]>([])
const dialog = ref(false)
const form = ref({ name: '', role: 'operator', username: '', password: '', phone: '', employee_no: '' })

async function load(): Promise<void> {
  rows.value = await api.persons()
}

async function create(): Promise<void> {
  await api.createPerson({ ...form.value })
  ElMessage.success('已新增')
  dialog.value = false
  form.value = { name: '', role: 'operator', username: '', password: '', phone: '', employee_no: '' }
  await load()
}

async function toggle(row: PersonOut): Promise<void> {
  if (row.status === 'active') await api.disablePerson(row.id)
  else await api.enablePerson(row.id)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>人员管理</h3>
      <el-button type="primary" @click="dialog = true">新增人员</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="name" label="姓名" width="100" />
      <el-table-column prop="role" label="角色" width="110" />
      <el-table-column prop="username" label="账号" width="120" />
      <el-table-column prop="employee_no" label="工号" width="100" />
      <el-table-column prop="phone" label="电话" />
      <el-table-column prop="status" label="状态" width="90" />
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="row.id !== auth.user?.id" text type="primary" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" title="新增人员" width="480px">
      <el-form label-width="80px">
        <el-form-item label="姓名"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role">
            <el-option label="值机员" value="operator" />
            <el-option label="检修班" value="maintenance" />
            <el-option v-if="auth.isDirector" label="机房主任" value="director" />
            <el-option v-if="auth.isAdmin" label="管理员" value="admin" />
          </el-select>
        </el-form-item>
        <el-form-item label="账号"><el-input v-model="form.username" /></el-form-item>
        <el-form-item label="初始密码"><el-input v-model="form.password" show-password /></el-form-item>
        <el-form-item label="工号"><el-input v-model="form.employee_no" /></el-form-item>
        <el-form-item label="电话"><el-input v-model="form.phone" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
```

- [ ] **Step 2: 班次配置**

`web/src/views/admin/ShiftsView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { ShiftOut } from '@/api/types'

const rows = ref<ShiftOut[]>([])
const dialog = ref(false)
const form = ref({ name: '', start_time: '08:00', end_time: '16:00', required_count: 1, color: '#409eff' })

async function load(): Promise<void> {
  rows.value = await api.shifts()
}

async function create(): Promise<void> {
  await api.createShift({ ...form.value, start_time: `${form.value.start_time}:00`, end_time: `${form.value.end_time}:00` })
  ElMessage.success('已新增班次')
  dialog.value = false
  await load()
}

async function disable(row: ShiftOut): Promise<void> {
  await api.disableShift(row.id)
  ElMessage.success('已停用')
  await load()
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>班次配置</h3>
      <el-button type="primary" @click="dialog = true">新增班次</el-button>
    </div>
    <el-table :data="rows">
      <el-table-column prop="name" label="名称" width="110" />
      <el-table-column prop="start_time" label="开始" width="100" />
      <el-table-column prop="end_time" label="结束" width="100" />
      <el-table-column prop="required_count" label="人数" width="80" />
      <el-table-column prop="status" label="状态" width="90" />
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button v-if="row.status === 'active'" text type="danger" @click="disable(row)">停用</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" title="新增班次" width="460px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="如：早班" /></el-form-item>
        <el-form-item label="开始">
          <el-time-picker v-model="form.start_time" value-format="HH:mm" format="HH:mm" />
        </el-form-item>
        <el-form-item label="结束">
          <el-time-picker v-model="form.end_time" value-format="HH:mm" format="HH:mm" />
        </el-form-item>
        <el-form-item label="人数">
          <el-input-number v-model="form.required_count" :min="1" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
```

- [ ] **Step 3: 模板管理**

`web/src/views/admin/TemplatesView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import type { PersonOut, ShiftOut, TemplateOut } from '@/api/types'

const templates = ref<TemplateOut[]>([])
const shifts = ref<ShiftOut[]>([])
const persons = ref<PersonOut[]>([])
const dialog = ref(false)
const cycleDays = ref(3)
const effectiveFrom = ref(new Date().toISOString().slice(0, 10))
const slots = ref<{ day_index: number; shift_def_id: number; person_id: number; slot_index: number }[]>([])

async function load(): Promise<void> {
  templates.value = await api.templates()
  shifts.value = await api.shifts()
  persons.value = (await api.persons()).filter((p) => p.status === 'active')
}

function addSlot(): void {
  slots.value.push({ day_index: 1, shift_def_id: shifts.value[0]?.id ?? 0, person_id: persons.value[0]?.id ?? 0, slot_index: 0 })
}

async function create(): Promise<void> {
  if (!slots.value.length) {
    ElMessage.warning('请至少添加一格')
    return
  }
  await api.createTemplate({
    cycle_days: cycleDays.value, effective_from: effectiveFrom.value, slots: slots.value,
  })
  ElMessage.success('新版本模板已创建，可到排班日历点击「续展/应用」生效')
  dialog.value = false
  slots.value = []
  await load()
}

async function apply(t: TemplateOut): Promise<void> {
  await api.applyTemplate(t.id)
  ElMessage.success('已按该模板重排未来排班')
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>排班模板</h3>
      <el-button type="primary" @click="dialog = true">新建版本</el-button>
    </div>

    <el-card v-for="t in templates" :key="t.id" class="tpl">
      <div class="head">
        <span>v{{ t.version }} · {{ t.cycle_days }} 天循环 · 生效 {{ t.effective_from }} · {{ t.status }}</span>
        <el-button v-if="t.status === 'active'" size="small" @click="apply(t)">按此模板重排</el-button>
      </div>
      <div class="slots">
        <el-tag v-for="(s, i) in t.slots" :key="i" size="small" style="margin: 2px">
          第{{ s.day_index }}天 / 班次{{ s.shift_def_id }} / 人员{{ s.person_id }}
        </el-tag>
      </div>
    </el-card>
    <el-empty v-if="!templates.length" description="暂无模板" />

    <el-dialog v-model="dialog" title="新建模板版本" width="640px">
      <el-form label-width="90px">
        <el-form-item label="循环天数"><el-input-number v-model="cycleDays" :min="1" :max="31" /></el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="effectiveFrom" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
      </el-form>
      <el-table :data="slots" size="small">
        <el-table-column label="第几天" width="100">
          <template #default="{ row }"><el-input-number v-model="row.day_index" :min="1" size="small" /></template>
        </el-table-column>
        <el-table-column label="班次">
          <template #default="{ row }">
            <el-select v-model="row.shift_def_id" size="small">
              <el-option v-for="s in shifts" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="人员">
          <template #default="{ row }">
            <el-select v-model="row.person_id" size="small">
              <el-option v-for="p in persons" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="岗位序号" width="110">
          <template #default="{ row }"><el-input-number v-model="row.slot_index" :min="0" size="small" /></template>
        </el-table-column>
      </el-table>
      <el-button style="margin-top: 8px" @click="addSlot">添加一格</el-button>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.tpl { margin-bottom: 10px; }
.head { display: flex; justify-content: space-between; align-items: center; }
.slots { margin-top: 8px; }
</style>
```

- [ ] **Step 4: 操作日志**

`web/src/views/admin/AuditView.vue`
```vue
<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'

const rows = ref<{ id: number; action: string; actor_id: number; room_id: number | null; target_type: string | null; target_id: number | null; created_at: string }[]>([])
const action = ref('')

async function load(): Promise<void> {
  rows.value = await api.auditLogs(action.value ? { action: action.value } : {})
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h3>操作日志</h3>
      <div>
        <el-input v-model="action" placeholder="动作，如 leave.reject" style="width: 220px" clearable />
        <el-button style="margin-left: 8px" @click="load">查询</el-button>
      </div>
    </div>
    <el-table :data="rows" size="small">
      <el-table-column prop="id" label="#" width="70" />
      <el-table-column prop="action" label="动作" width="200" />
      <el-table-column prop="actor_id" label="操作人" width="90" />
      <el-table-column prop="room_id" label="机房" width="80" />
      <el-table-column label="对象">
        <template #default="{ row }">{{ row.target_type ?? '-' }} #{{ row.target_id ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="时间">
        <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
      </el-table-column>
    </el-table>
  </div>
</template>
```

- [ ] **Step 5: 系统管理**

`web/src/views/admin/SystemView.vue`
```vue
<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const holidays = ref<{ id: number; holiday_date: string; name: string }[]>([])
const form = ref({ holiday_date: '', name: '', type: 'holiday' })

async function load(): Promise<void> {
  holidays.value = await api.holidays()
}

async function addHoliday(): Promise<void> {
  if (!form.value.holiday_date || !form.value.name) return
  await api.createHoliday({ ...form.value })
  ElMessage.success('已添加节假日')
  form.value = { holiday_date: '', name: '', type: 'holiday' }
  await load()
}

async function resetDemo(): Promise<void> {
  await ElMessageBox.confirm('将清空全部数据并重建演示数据，确认继续？', '重置演示数据', { type: 'warning' })
  await api.resetDemo()
  ElMessage.success('演示数据已重建，请用 admin / admin123 重新登录')
  auth.logout()
  location.href = '/login'
}

onMounted(load)
</script>

<template>
  <div class="page">
    <el-card header="节假日">
      <el-form inline>
        <el-form-item label="日期">
          <el-date-picker v-model="form.holiday_date" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="如：元旦" /></el-form-item>
        <el-form-item><el-button type="primary" @click="addHoliday">添加</el-button></el-form-item>
      </el-form>
      <el-table :data="holidays" size="small">
        <el-table-column prop="holiday_date" label="日期" width="120" />
        <el-table-column prop="name" label="名称" />
      </el-table>
    </el-card>

    <el-card header="演示数据" style="margin-top: 12px">
      <p class="hint">重置后管理员账号为 admin / admin123，其余演示账号密码 123456。</p>
      <el-button type="danger" @click="resetDemo">重置演示数据</el-button>
    </el-card>
  </div>
</template>

<style scoped>
.hint { color: #909399; font-size: 13px; }
</style>
```

- [ ] **Step 6: 全量构建并提交**

Run:
```bash
npm run build
```
Expected: 0 错误。

```bash
git add web/src/views/admin && git commit -m "feat(web): admin pages for persons shifts templates audit and system"
```

---

## Task 12: 机房初始化向导

**Files:**
- Create: `web/src/views/admin/WizardView.vue`
- Modify: `web/src/router/index.ts`（已含路由）
- Modify: `web/src/layouts/AppLayout.vue`（已含菜单）

- [ ] **Step 1: 写向导页**

`web/src/views/admin/WizardView.vue`
```vue
<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import http from '@/api/client'
import { api } from '@/api/endpoints'
import type { TemplateOut } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const step = ref(0)
const form = ref({ station_name: '', room_name: '' })
const counts = ref({ shifts: 0, persons: 0, templates: 0 })
const templates = ref<TemplateOut[]>([])
const chosen = ref<number | null>(null)

async function load(): Promise<void> {
  const [shifts, persons, tpls] = await Promise.all([api.shifts(), api.persons(), api.templates()])
  counts.value = { shifts: shifts.length, persons: persons.length, templates: tpls.length }
  templates.value = tpls
  chosen.value = tpls.find((t) => t.status === 'active')?.id ?? null
}

async function createOrg(): Promise<void> {
  if (!auth.isAdmin) {
    ElMessage.warning('仅管理员可创建台站与机房')
    return
  }
  if (!form.value.station_name || !form.value.room_name) {
    ElMessage.warning('请填写台站与机房名称')
    return
  }
  const station = await http.post('/stations', { name: form.value.station_name }).then((r) => r.data)
  await http.post('/rooms', { station_id: station.id, name: form.value.room_name })
  ElMessage.success('台站与机房已创建')
  step.value = 1
  await load()
}

async function applyTemplate(): Promise<void> {
  if (!chosen.value) {
    ElMessage.warning('请先创建排班模板')
    return
  }
  await api.applyTemplate(chosen.value)
  ElMessage.success('已按模板生成排班，可到排班日历查看')
  step.value = 3
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-title"><h3>机房初始化向导</h3></div>
    <el-steps :active="step" finish-status="success" style="margin-bottom: 20px">
      <el-step title="建台站机房" />
      <el-step title="配班次" />
      <el-step title="配模板与人员" />
      <el-step title="生成排班" />
    </el-steps>

    <el-card v-if="step === 0">
      <el-form label-width="100px" style="max-width: 460px">
        <el-form-item label="台站名称">
          <el-input v-model="form.station_name" placeholder="如：重庆广播发射台" />
        </el-form-item>
        <el-form-item label="机房名称">
          <el-input v-model="form.room_name" placeholder="如：中波机房" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="createOrg">创建并继续</el-button>
          <el-button v-if="!auth.isAdmin" @click="step = 1">跳过（机房已存在）</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="step === 1">
      <p>当前班次定义：<b>{{ counts.shifts }}</b> 个。请先配置班次（名称、起止时间、每班人数）。</p>
      <el-button type="primary" @click="router.push('/admin/shifts')">去配置班次</el-button>
      <el-button @click="step = 2">已完成，下一步</el-button>
    </el-card>

    <el-card v-if="step === 2">
      <p>
        人员：<b>{{ counts.persons }}</b> 人；模板：<b>{{ counts.templates }}</b> 个。
      </p>
      <el-button @click="router.push('/admin/persons')">去添加人员</el-button>
      <el-button @click="router.push('/admin/templates')">去创建模板</el-button>
      <div style="margin-top: 16px">
        <el-select v-model="chosen" placeholder="选择要应用的模板" style="width: 240px">
          <el-option v-for="t in templates" :key="t.id" :value="t.id"
                     :label="`v${t.version} · ${t.cycle_days} 天循环 · ${t.effective_from}`" />
        </el-select>
        <el-button type="primary" style="margin-left: 8px" @click="applyTemplate">生成排班</el-button>
      </div>
    </el-card>

    <el-card v-if="step === 3">
      <el-result icon="success" title="初始化完成" sub-title="排班已生成，可到排班日历查看或微调模板后重排。" />
      <el-button type="primary" @click="router.push('/roster')">查看排班日历</el-button>
    </el-card>
  </div>
</template>
```

- [ ] **Step 2: 构建并提交**

Run: `npm run build`。验证：管理员可按 4 步完成建站/机房、跳转配置、应用模板并跳转日历；主任可从第 2 步开始。

```bash
git add web/src/views/admin/WizardView.vue && git commit -m "feat(web): room initialization wizard"
```

---

## 前端验收清单（对照规格 §9.1）

- [ ] ≥1024px 桌面三栏/侧栏布局；<768px 单列布局可用；
- [ ] 登录 → 首页驾驶舱（今日班次、安全天数、待办）；
- [ ] 月历看班，本人班次高亮，点两格发起换班；
- [ ] 请假支持按周勾选与按日期范围，跳过原因可见；
- [ ] 主任审批驳回、批量指派顶班、强制/撤销；
- [ ] 变更中心确认/拒绝换班与代班；
- [ ] 日志填写时间窗与只读态正确，平安天数展示；
- [ ] 月度考勤各班次列、请假/顶班/代班计数正确，可看个人明细；
- [ ] 消息已读/全部已读；个人中心生成小程序绑定码；
- [ ] 人员/班次/模板/审计/系统页按角色可见。
