/// <reference types="@dcloudio/types" />

declare const wx: {
  cloud: {
    init: (opts: { env: string; traceUser?: boolean }) => void
    callContainer: (opts: {
      config: { env: string }
      path: string
      method: string
      header?: Record<string, string>
      data?: unknown
      success: (res: { statusCode: number; data: unknown; header: Record<string, string> }) => void
      fail: (err: unknown) => void
    }) => void
  }
}

interface ImportMetaEnv {
  readonly VITE_CLOUDBASE_ENV: string
  readonly VITE_ANYSERVICE_NAME: string
  readonly VITE_API_BASE: string
  readonly VITE_API_BASE_HOST: string
  readonly VITE_CLOUD_MODE: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
