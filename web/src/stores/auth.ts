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
  const isOperator = computed(() => user.value?.role === 'operator')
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

  return { user, isLoggedIn, isDirector, isAdmin, isOperator, canManage, login, logout }
})
