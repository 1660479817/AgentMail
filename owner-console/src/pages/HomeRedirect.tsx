import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/store/auth'

export function HomeRedirect() {
  const token = useAuthStore((s) => s.token)
  const [target, setTarget] = useState<string | null>(null)

  useEffect(() => {
    if (!token) return
    let cancelled = false
    apiFetch<{ inboxes: { inbox_id: string }[] }>(
      '/v0/extensions/llmworld/owner/inboxes',
      token,
    )
      .then((d) => {
        if (cancelled) return
        const first = d.inboxes?.[0]?.inbox_id
        setTarget(first ? `/inboxes/${encodeURIComponent(first)}` : '/mailboxes')
      })
      .catch(() => {
        if (!cancelled) setTarget('/mailboxes')
      })
    return () => {
      cancelled = true
    }
  }, [token])

  if (!target) {
    return <p className="text-sm text-[var(--color-muted-foreground)]">加载中…</p>
  }
  return <Navigate to={target} replace />
}
