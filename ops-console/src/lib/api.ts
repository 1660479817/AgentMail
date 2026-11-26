export type ApiError = {
  ok?: boolean
  error?: string
  message?: string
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
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(path, { ...init, headers })
  const data = (await parseJson(res)) as T & ApiError
  if (!res.ok) {
    const err = new Error(data.message || data.error || `HTTP ${res.status}`)
    ;(err as Error & { status: number; payload: unknown }).status = res.status
    ;(err as Error & { status: number; payload: unknown }).payload = data
    throw err
  }
  return data
}
