import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'motion/react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/store/auth'

type Overview = {
  ok?: boolean
  organizations: number
  pods: number
  domains: number
  inboxes: number
  inboxes_active: number
  api_keys: number
  api_keys_enabled: number
  messages_today: number
  day?: string
}

export function OverviewPage() {
  const token = useAuthStore((s) => s.token)
  const [stats, setStats] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!token) return
    let cancelled = false
    ;(async () => {
      try {
        const data = await apiFetch<Overview>(
          '/v0/extensions/llmworld/ops/stats/overview',
          token,
        )
        if (!cancelled) setStats(data)
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [token])

  const cards: {
    label: string
    value: number | undefined
    to?: string
  }[] = [
    { label: '账号', value: stats?.organizations, to: '/organizations' },
    { label: '工作区', value: stats?.pods, to: '/organizations' },
    { label: '业务邮箱', value: stats?.inboxes, to: '/organizations' },
    { label: '活跃邮箱', value: stats?.inboxes_active, to: '/organizations' },
    { label: 'API Key', value: stats?.api_keys, to: '/organizations' },
    { label: '启用中 Key', value: stats?.api_keys_enabled, to: '/organizations' },
    { label: '今日消息', value: stats?.messages_today },
  ]

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">总览</h1>
        <p className="mt-1 text-sm text-[var(--color-muted-foreground)]">
          只读指标。联系邮箱用于验人；业务邮箱用于收发——二者不同。
          {stats?.day ? ` · ${stats.day}` : ''}
        </p>
      </div>
      {error ? <p className="text-sm text-[var(--color-destructive)]">{error}</p> : null}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((c) => {
          const inner = (
            <>
              <CardHeader>
                <CardTitle className="text-sm font-medium text-[var(--color-muted-foreground)]">
                  {c.label}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-3xl font-semibold tabular-nums">
                  {c.value === undefined ? '…' : c.value}
                </div>
              </CardContent>
            </>
          )
          return c.to ? (
            <Link key={c.label} to={c.to} className="block transition-opacity hover:opacity-90">
              <Card className="h-full">{inner}</Card>
            </Link>
          ) : (
            <Card key={c.label}>{inner}</Card>
          )
        })}
      </div>
    </motion.div>
  )
}
