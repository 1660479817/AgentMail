import type { ApiError } from '@/lib/api'
import { readStoredLang, type Lang } from '@/i18n/storage'

export const OWNER_SESSION_EXPIRED = 'owner-session-expired'

const messages: Record<
  Lang,
  {
    fallback: string
    sessionExpired: string
    forbidden: string
    notFound: string
    rateLimited: string
    unavailable: string
  }
> = {
  en: {
    fallback: 'Something went wrong',
    sessionExpired: 'Your session expired. Please sign in again.',
    forbidden: 'You don’t have permission to do this',
    notFound: 'Not found',
    rateLimited: 'Too many requests. Try again later.',
    unavailable: 'Service is temporarily unavailable. Try again later.',
  },
  zh: {
    fallback: '操作失败',
    sessionExpired: '登录已过期，请重新登录',
    forbidden: '没有权限执行此操作',
    notFound: '未找到相关资源',
    rateLimited: '请求过于频繁，请稍后再试',
    unavailable: '服务暂时不可用，请稍后再试',
  },
}

export function humanizeError(err: unknown, fallback?: string): string {
  const m = messages[readStoredLang()]
  const fb = fallback || m.fallback
  const status = (err as { status?: number }).status
  const payload = (err as { payload?: ApiError }).payload
  const raw =
    payload?.message ||
    payload?.error ||
    (err instanceof Error ? err.message : '') ||
    fb
  const lower = String(raw).toLowerCase()

  if (
    status === 401 ||
    lower.includes('invalid owner session') ||
    lower.includes('unauthorized') ||
    payload?.code === 'unauthorized' ||
    payload?.code === 'invalid_session'
  ) {
    return m.sessionExpired
  }
  if (status === 403) return payload?.message || m.forbidden
  if (status === 404) return payload?.message || m.notFound
  if (status === 429) return payload?.message || m.rateLimited
  if (status && status >= 500) return payload?.message || m.unavailable

  return raw || fb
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
