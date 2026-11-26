import type { ApiError } from '@/lib/api'

export const OWNER_SESSION_EXPIRED = 'owner-session-expired'

export function humanizeError(err: unknown, fallback = '操作失败'): string {
  const status = (err as { status?: number }).status
  const payload = (err as { payload?: ApiError }).payload
  const raw =
    payload?.message ||
    payload?.error ||
    (err instanceof Error ? err.message : '') ||
    fallback
  const lower = String(raw).toLowerCase()

  if (
    status === 401 ||
    lower.includes('invalid owner session') ||
    lower.includes('unauthorized') ||
    payload?.code === 'unauthorized' ||
    payload?.code === 'invalid_session'
  ) {
    return '登录已过期，请重新登录'
  }
  if (status === 403) return payload?.message || '没有权限执行此操作'
  if (status === 404) return payload?.message || '未找到相关资源'
  if (status === 429) return payload?.message || '请求过于频繁，请稍后再试'
  if (status && status >= 500) return payload?.message || '服务暂时不可用，请稍后再试'

  return raw || fallback
}

export function isSessionExpiredError(err: unknown): boolean {
  const status = (err as { status?: number }).status
  const payload = (err as { payload?: ApiError }).payload
  const raw = String(
    payload?.message || payload?.error || (err instanceof Error ? err.message : ''),
  ).toLowerCase()
  return (
    status === 401 ||
    raw.includes('invalid owner session') ||
    raw.includes('unauthorized') ||
    payload?.code === 'unauthorized' ||
    payload?.code === 'invalid_session'
  )
}

export function notifySessionExpired() {
  window.dispatchEvent(new Event(OWNER_SESSION_EXPIRED))
}
