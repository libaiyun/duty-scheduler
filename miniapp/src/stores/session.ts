import { reactive } from 'vue'

const ACCESS = 'duty_access'
const REFRESH = 'duty_refresh'
const PROFILE = 'duty_profile'

export interface Profile {
  person_id: number
  name: string
  role: string
  room_id: number | null
}

export const session = reactive({
  access: '' as string,
  refresh: '' as string,
  profile: null as Profile | null,

  hydrate(): void {
    this.access = uni.getStorageSync(ACCESS) || ''
    this.refresh = uni.getStorageSync(REFRESH) || ''
    this.profile = uni.getStorageSync(PROFILE) || null
  },

  setTokens(access: string, refresh: string): void {
    this.access = access
    this.refresh = refresh
    uni.setStorageSync(ACCESS, access)
    uni.setStorageSync(REFRESH, refresh)
  },

  setProfile(profile: Profile): void {
    this.profile = profile
    uni.setStorageSync(PROFILE, profile)
  },

  clear(): void {
    this.access = ''
    this.refresh = ''
    this.profile = null
    uni.removeStorageSync(ACCESS)
    uni.removeStorageSync(REFRESH)
    uni.removeStorageSync(PROFILE)
  },
})
