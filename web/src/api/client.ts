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
    const body = error.response?.data as any
    const message =
      body?.detail?.message ??
      body?.error?.message ??
      error.message ??
      '网络异常，请稍后重试'
    ElMessage.error(message)
    return Promise.reject(error)
  },
)

export default http
