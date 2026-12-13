<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const isMobile = ref(window.innerWidth < 768)
const collapsed = ref(isMobile.value) // 窄屏默认收起侧边栏，避免遮挡内容
const unread = ref(0)

function onResize(): void { isMobile.value = window.innerWidth < 768 }
function onMenuSelect(): void { if (isMobile.value) collapsed.value = true }

async function loadUnread(): Promise<void> {
  try {
    unread.value = (await api.unreadCount()).count
  } catch {
    unread.value = 0
  }
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  loadUnread()
})
onBeforeUnmount(() => window.removeEventListener('resize', onResize))
watch(() => route.fullPath, loadUnread)

const roleLabel: Record<string, string> = {
  operator: '值机员', maintenance: '检修班', director: '机房主任', admin: '管理员',
}

interface MenuItem { path: string; label: string; roles?: string[] }

const menus = computed<MenuItem[]>(() => {
  // admin：纯系统管理，不管业务
  if (auth.isAdmin) {
    return [
      { path: '/admin/org', label: '台站机房管理' },
      { path: '/admin/persons', label: '人员管理' },
      { path: '/admin/audit', label: '操作日志' },
      { path: '/admin/system', label: '系统管理' },
      { path: '/admin/holidays', label: '节假日' },
      { path: '/admin/wizard', label: '初始化向导' },
      { path: '/profile', label: '个人中心' },
    ]
  }

  const base: MenuItem[] = [
    { path: '/dashboard', label: '首页' },
    { path: '/roster', label: '排班日历' },
  ]
  // 仅值机员有请假功能；检修班/主任走审批与顶班
  if (auth.user?.role === 'operator') {
    base.push({ path: '/leaves', label: '我的请假' })
  }
  base.push(
    { path: '/changes', label: '变更中心' },
    { path: '/logs', label: '值班日志' },
    { path: '/attendance', label: '考勤统计' },
    { path: '/messages', label: '消息中心' },
  )
  if (auth.isDirector) base.push({ path: '/approval', label: '审批与顶班' })
  if (auth.isDirector) {
    base.push({ path: '/admin/persons', label: '人员管理' })
    base.push({ path: '/admin/audit', label: '操作日志' })
    base.push({ path: '/admin/shifts', label: '班次配置' })
    base.push({ path: '/admin/templates', label: '排班模板' })
    base.push({ path: '/admin/wizard', label: '初始化向导' })
  }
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
      <el-menu :default-active="route.path" router background-color="#1f2d3d" text-color="#cfd8e3" active-text-color="#409eff" @select="onMenuSelect">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <span class="menu-label">{{ item.label }}</span>
          <el-badge v-if="item.path === '/messages' && unread" :value="unread" class="menu-badge" />
        </el-menu-item>
      </el-menu>
    </el-aside>
    <div v-if="isMobile && !collapsed" class="mask" @click="collapsed = true" />
    <el-container>
      <el-header class="header">
        <div class="left">
          <el-button text @click="collapsed = !collapsed">{{ collapsed ? '☰' : '«' }}</el-button>
          <span class="title">{{ route.meta.title }}</span>
        </div>
        <div class="right">
          <el-badge :value="unread" :hidden="!unread">
            <el-button text @click="router.push('/messages')">🔔 消息</el-button>
          </el-badge>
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
.menu-label { flex: 1; }
.menu-badge { display: inline-flex; }
.mask { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.3); z-index: 5; }
@media (max-width: 768px) {
  .aside { position: fixed; z-index: 10; height: 100%; }
  .who { display: none; }
}
</style>
