import { useEffect, useState } from 'react'
import { Navigate, useSearchParams } from 'react-router-dom'
import { InlineError, PageSkeleton } from '@/components/EmptyState'
import { useConsoleCopy } from '@/i18n/console'
import { apiFetch } from '@/lib/api'
import { humanizeError } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'
import { InboxWorkspacePage } from '@/pages/InboxWorkspace'

/** Logged-in entry: first inbox workspace, or empty create surface. */
export function HomeRedirect() {
  const token = useAuthStore((s) => s.token)
  const t = useConsoleCopy()
  const [searchParams] = useSearchParams()
  const [firstId, setFirstId] = useState<string | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!token) return
    let cancelled = false
    setError(null)
    setFirstId(undefined)
    apiFetch<{ inboxes: Array<{ inbox_id: string }> }>(
      '/v0/extensions/llmworld/owner/inboxes',
      token,
    )
      .then((d) => {
        if (cancelled) return
        setFirstId(d.inboxes?.[0]?.inbox_id ?? null)
      })
      .catch((err) => {
        if (cancelled) return
        setError(humanizeError(err, t.common.loadFailed))
      })
    return () => {
      cancelled = true
    }
  }, [token, attempt, t.common.loadFailed])

  if (error) {
    return (
      <InlineError message={error} onRetry={() => setAttempt((n) => n + 1)} />
    )
  }

  if (firstId === undefined) return <PageSkeleton rows={2} />

  const newQs = searchParams.get('new') === '1' ? '?new=1' : ''

  if (firstId) {
    return <Navigate to={`/inboxes/${encodeURIComponent(firstId)}${newQs}`} replace />
  }

  // No inboxes yet — render workspace empty state (supports ?new=1)
  return <InboxWorkspacePage />
}
