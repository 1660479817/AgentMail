/**
 * 本机信任设备 / 一键登录（本地 persist）。
 * 登录页 UI 暂未启用；后端 device_token 与本 store 先保留，后续再接。
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type TrustedDevice = {
  email: string
  device_token: string
  device_expires_at: string
}

/** 本机最多记住几个账号；超出时丢掉最旧的 */
export const MAX_TRUSTED_DEVICES = 5

type DevicesState = {
  devices: TrustedDevice[]
  rememberDevice: (device: TrustedDevice) => void
  removeDevice: (email: string) => void
  removeByToken: (device_token: string) => void
}

function isActive(d: TrustedDevice, now = Date.now()) {
  if (!d.device_token || !d.email) return false
  if (!d.device_expires_at) return true
  const exp = Date.parse(d.device_expires_at)
  return Number.isNaN(exp) || exp > now
}

export const useDevicesStore = create<DevicesState>()(
  persist(
    (set, get) => ({
      devices: [],
      rememberDevice: (device) => {
        const email = device.email.trim().toLowerCase()
        const next: TrustedDevice = {
          email,
          device_token: device.device_token,
          device_expires_at: device.device_expires_at,
        }
        const rest = get().devices.filter(
          (d) => d.email.trim().toLowerCase() !== email,
        )
        const merged = [next, ...rest]
          .filter((d) => isActive(d))
          .slice(0, MAX_TRUSTED_DEVICES)
        set({ devices: merged })
      },
      removeDevice: (email) => {
        const key = email.trim().toLowerCase()
        set({
          devices: get().devices.filter(
            (d) => d.email.trim().toLowerCase() !== key,
          ),
        })
      },
      removeByToken: (device_token) => {
        set({
          devices: get().devices.filter((d) => d.device_token !== device_token),
        })
      },
    }),
    {
      name: 'llmworld-owner-devices',
      onRehydrateStorage: () => (state) => {
        if (!state) return
        const now = Date.now()
        const trimmed = state.devices
          .filter((d) => isActive(d, now))
          .slice(0, MAX_TRUSTED_DEVICES)
        if (trimmed.length !== state.devices.length) {
          state.devices = trimmed
        }
      },
    },
  ),
)

export function listActiveDevices(devices: TrustedDevice[]): TrustedDevice[] {
  const now = Date.now()
  return devices.filter((d) => isActive(d, now)).slice(0, MAX_TRUSTED_DEVICES)
}
