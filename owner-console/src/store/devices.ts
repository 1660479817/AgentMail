import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type TrustedDevice = {
  email: string
  device_token: string
  device_expires_at: string
}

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
        set({ devices: [next, ...rest].filter((d) => isActive(d)) })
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
    { name: 'llmworld-owner-devices' },
  ),
)

export function listActiveDevices(devices: TrustedDevice[]): TrustedDevice[] {
  const now = Date.now()
  return devices.filter((d) => isActive(d, now))
}
