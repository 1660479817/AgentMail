export type ApiError = {
  ok?: boolean
  error?: string
  message?: string
  code?: string
  retry_after_seconds?: number
}

async function parseJson(res: Response) {
  const text = await res.text()
  if (!text) return {}
  try {
    return JSON.parse(text) as Record<string, unknown>
  } catch {
    return { message: text }
  }
}

export async function apiFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  const isForm =
    typeof FormData !== 'undefined' && init.body instanceof FormData
  if (init.body && !headers.has('Content-Type') && !isForm) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(path, { ...init, headers })
  const data = (await parseJson(res)) as T & ApiError
  if (!res.ok) {
    const message = data.message || data.error || `HTTP ${res.status}`
    const err = new Error(message)
    ;(err as Error & { status: number; payload: unknown }).status = res.status
    ;(err as Error & { status: number; payload: unknown }).payload = data
    const lower = String(message).toLowerCase()
    if (
      res.status === 401 ||
      lower.includes('invalid owner session') ||
      data.code === 'unauthorized' ||
      data.code === 'invalid_session'
    ) {
      window.dispatchEvent(new Event('owner-session-expired'))
    }
    throw err
  }
  return data
}

/** Authenticated binary fetch (e.g. avatar image). */
export async function apiFetchBlob(
  path: string,
  token: string | null,
): Promise<Blob> {
  const headers = new Headers({ Accept: '*/*' })
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(path, { headers })
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`)
  }
  return res.blob()
}

export const ownerApi = {
  requestOtp: (email: string) =>
    apiFetch<{ ok: boolean; message: string; cooldown_seconds?: number }>(
      '/v0/extensions/llmworld/owner/login/request',
      null,
      { method: 'POST', body: JSON.stringify({ email }) },
    ),
  verifyOtp: (email: string, otp_code: string) =>
    apiFetch<{
      owner_session: string
      email: string
      expires_at: string
      device_token?: string
      device_expires_at?: string
    }>('/v0/extensions/llmworld/owner/login/verify', null, {
      method: 'POST',
      body: JSON.stringify({ email, otp_code }),
    }),
  loginDevice: (device_token: string) =>
    apiFetch<{
      owner_session: string
      email: string
      expires_at: string
      device_token?: string
      device_expires_at?: string
    }>('/v0/extensions/llmworld/owner/login/device', null, {
      method: 'POST',
      body: JSON.stringify({ device_token }),
    }),
  revokeDevice: (device_token: string) =>
    apiFetch<{ ok: boolean }>(
      '/v0/extensions/llmworld/owner/login/device/revoke',
      null,
      { method: 'POST', body: JSON.stringify({ device_token }) },
    ),
  logout: (token: string) =>
    apiFetch<{ ok: boolean }>('/v0/extensions/llmworld/owner/logout', token, {
      method: 'POST',
    }),
  claim: (claimToken: string) =>
    apiFetch<{
      inbox_id: string
      email: string
      api_key: string
      api_key_id: string
      organization_id: string
      base_url: string
      message: string
    }>(`/v0/extensions/llmworld/owner/claim/${encodeURIComponent(claimToken)}`, null),
}
