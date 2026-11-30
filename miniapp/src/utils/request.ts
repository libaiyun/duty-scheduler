import { session } from '@/stores/session'

const API_BASE = import.meta.env.VITE_API_BASE ?? '/api/v1'
const CLOUD_ENV = import.meta.env.VITE_CLOUDBASE_ENV ?? ''
const SERVICE_NAME = import.meta.env.VITE_ANYSERVICE_NAME ?? 'duty-scheduler'
const CLOUD_MODE = (import.meta.env.VITE_CLOUD_MODE ?? 'true') === 'true'

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  data?: Record<string, unknown> | undefined
  query?: Record<string, string | number | undefined>
  auth?: boolean
}

function buildPath(path: string, query?: RequestOptions['query']): string {
  const params = Object.entries(query ?? {})
    .filter(([, v]) => v !== undefined && v !== '')
    .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`)
  return `${API_BASE}${path}${params.length ? `?${params.join('&')}` : ''}`
}

type HttpMethod = NonNullable<RequestOptions['method']>

function cloudCall(path: string, method: HttpMethod, header: Record<string, string>, data?: unknown): Promise<{ statusCode: number; data: any }> {
  return new Promise((resolve, reject) => {
    wx.cloud.callContainer({
      config: { env: CLOUD_ENV },
      path,
      method,
      header: { 'X-WX-SERVICE': 'tcbanyservice', 'X-AnyService-Name': SERVICE_NAME, ...header },
      data,
      success: resolve,
      fail: reject,
    })
  })
}

function uniCall(path: string, method: HttpMethod, header: Record<string, string>, data?: unknown): Promise<{ statusCode: number; data: any }> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${import.meta.env.VITE_API_BASE_HOST ?? 'http://127.0.0.1:8000'}${path}`,
      method: method as UniApp.RequestOptions['method'],
      header,
      data: data as UniApp.RequestOptions['data'],
      success: (res) => resolve({ statusCode: res.statusCode ?? 0, data: res.data }),
      fail: reject,
    })
  })
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  if (CLOUD_MODE) wx.cloud.init({ env: CLOUD_ENV })
  const header: Record<string, string> = { 'Content-Type': 'application/json' }
  if (options.auth !== false && session.access) header.Authorization = `Bearer ${session.access}`

  const fullPath = buildPath(path, options.query)
  const method = options.method ?? 'GET'
  const call = CLOUD_MODE ? cloudCall : uniCall
  let res = await call(fullPath, method, header, options.data)

  if (res.statusCode === 401 && session.refresh) {
    const refreshed = await refresh()
    if (refreshed) {
      header.Authorization = `Bearer ${session.access}`
      res = await call(fullPath, method, header, options.data)
    }
  }

  if (res.statusCode >= 400) {
    const message = res.data?.error?.message ?? '请求失败'
    uni.showToast({ title: message, icon: 'none' })
    throw new Error(message)
  }
  return res.data as T
}

async function refresh(): Promise<boolean> {
  try {
    const data = await request<{ access_token: string; refresh_token: string }>('/auth/refresh', {
      method: 'POST', data: { refresh_token: session.refresh }, auth: false,
    })
    session.setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    session.clear()
    uni.reLaunch({ url: '/pages/login/index' })
    return false
  }
}
