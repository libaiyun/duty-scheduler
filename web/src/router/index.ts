import { createRouter, createWebHistory } from 'vue-router'

import { tokens } from '@/api/client'

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    children: [
      { path: '', redirect: '/dashboard' },
      { path: 'dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: '首页', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'roster', name: 'roster', component: () => import('@/views/RosterView.vue'), meta: { title: '排班日历', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'leaves', name: 'leaves', component: () => import('@/views/LeavesView.vue'), meta: { title: '我的请假', roles: ['operator'] } },
      { path: 'leaves/apply', name: 'leave-apply', component: () => import('@/views/LeaveApplyView.vue'), meta: { title: '发起请假', roles: ['operator'] } },
      { path: 'leaves/:id', name: 'leave-detail', component: () => import('@/views/LeaveDetailView.vue'), meta: { title: '请假详情', roles: ['operator', 'director', 'admin'] } },
      { path: 'swaps/apply', name: 'swap-apply', component: () => import('@/views/SwapApplyView.vue'), meta: { title: '发起换班', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'approval', name: 'approval', component: () => import('@/views/ApprovalView.vue'), meta: { title: '审批与顶班', roles: ['director'] } },
      { path: 'changes', name: 'changes', component: () => import('@/views/ChangesView.vue'), meta: { title: '变更中心', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'logs', name: 'logs', component: () => import('@/views/DutyLogsView.vue'), meta: { title: '值班日志', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'attendance', name: 'attendance', component: () => import('@/views/AttendanceView.vue'), meta: { title: '考勤统计', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'messages', name: 'messages', component: () => import('@/views/MessagesView.vue'), meta: { title: '消息中心', roles: ['operator', 'maintenance', 'director'] } },
      { path: 'profile', name: 'profile', component: () => import('@/views/ProfileView.vue'), meta: { title: '个人中心' } },
      { path: 'admin/org', name: 'admin-org', component: () => import('@/views/admin/OrgView.vue'), meta: { title: '台站机房管理', roles: ['admin'] } },
      { path: 'admin/persons', name: 'admin-persons', component: () => import('@/views/admin/PersonsView.vue'), meta: { title: '人员管理', roles: ['director', 'admin'] } },
      { path: 'admin/shifts', name: 'admin-shifts', component: () => import('@/views/admin/ShiftsView.vue'), meta: { title: '班次配置', roles: ['director'] } },
      { path: 'admin/templates', name: 'admin-templates', component: () => import('@/views/admin/TemplatesView.vue'), meta: { title: '排班模板', roles: ['director'] } },
      { path: 'admin/audit', name: 'admin-audit', component: () => import('@/views/admin/AuditView.vue'), meta: { title: '操作日志', roles: ['director', 'admin'] } },
      { path: 'admin/system', name: 'admin-system', component: () => import('@/views/admin/SystemView.vue'), meta: { title: '系统管理', roles: ['admin'] } },
      { path: 'admin/holidays', name: 'admin-holidays', component: () => import('@/views/admin/HolidaysView.vue'), meta: { title: '节假日', roles: ['admin'] } },
      { path: 'admin/wizard', name: 'admin-wizard', component: () => import('@/views/admin/WizardView.vue'), meta: { title: '初始化向导', roles: ['director', 'admin'] } },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

/** admin 登录后的默认首页 */
const ADMIN_HOME = '/admin/org'

function defaultHome(role: string): string {
  return role === 'admin' ? ADMIN_HOME : '/dashboard'
}

router.beforeEach((to) => {
  if (to.meta.public) return true
  if (!tokens.access) return { path: '/login', query: { redirect: to.fullPath } }

  const token = tokens.access
  const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))

  // 根路径按角色分流
  if (to.path === '/') return { path: defaultHome(payload.role) }

  const roles = to.meta.roles as string[] | undefined
  if (roles && !roles.includes(payload.role)) {
    return { path: defaultHome(payload.role) }
  }
  return true
})

export default router
