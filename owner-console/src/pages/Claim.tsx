import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { ownerApi } from '@/lib/api'

type ClaimOk = {
  inbox_id: string
  email: string
  api_key: string
  api_key_id: string
  organization_id: string
  base_url: string
  message: string
}

function cacheKey(token: string) {
  return `llmworld-claim:${token}`
}

export function ClaimPage() {
  const { token = '' } = useParams()
  const [data, setData] = useState<ClaimOk | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!token) return
    const key = cacheKey(token)
    try {
      const cached = sessionStorage.getItem(key)
      if (cached) {
        const parsed = JSON.parse(cached) as { ok?: ClaimOk; error?: string }
        if (parsed.ok) {
          setData(parsed.ok)
          return
        }
        if (parsed.error) {
          setError(parsed.error)
          return
        }
      }
    } catch {
      /* ignore */
    }

    let cancelled = false
    ;(async () => {
      try {
        const res = await ownerApi.claim(token)
        if (cancelled) return
        setData(res)
        sessionStorage.setItem(key, JSON.stringify({ ok: res }))
      } catch (err) {
        const payload = (err as { payload?: { message?: string } }).payload
        const msg = payload?.message || (err instanceof Error ? err.message : '领取失败')
        if (cancelled) return
        setError(msg)
        sessionStorage.setItem(key, JSON.stringify({ error: msg }))
      }
    })()
    return () => {
      cancelled = true
    }
  }, [token])

  async function copyKey() {
    if (!data?.api_key) return
    await navigator.clipboard.writeText(data.api_key)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--color-background)] p-6">
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="w-full max-w-lg"
      >
        <Card>
          <CardHeader>
            <CardTitle className="text-[var(--color-primary)]">领取 API Key</CardTitle>
            <CardDescription>
              密钥只展示一次。复制后交给你的 Agent，并妥善保管。
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!data && !error ? (
              <p className="text-sm text-[var(--color-muted-foreground)]">正在领取…</p>
            ) : null}
            {error ? (
              <div className="space-y-3">
                <p className="text-sm text-[var(--color-destructive)]">{error}</p>
                <p className="text-sm text-[var(--color-muted-foreground)]">
                  链接可能已使用或过期。可登录控制台，在邮箱详情中「重新领取」。
                </p>
                <Button asChild variant="outline">
                  <Link to="/login">去登录</Link>
                </Button>
              </div>
            ) : null}
            {data ? (
              <div className="space-y-4">
                <div>
                  <div className="text-xs text-[var(--color-muted-foreground)]">邮箱</div>
                  <div className="font-mono text-sm font-medium">{data.email}</div>
                </div>
                <div>
                  <div className="text-xs text-[var(--color-muted-foreground)]">Base URL</div>
                  <div className="font-mono text-sm">{data.base_url}</div>
                </div>
                <div>
                  <div className="mb-1 text-xs text-[var(--color-muted-foreground)]">API Key</div>
                  <div className="break-all rounded-lg border border-[var(--color-border)] bg-[var(--color-muted)] p-3 font-mono text-xs">
                    {data.api_key}
                  </div>
                </div>
                <p className="text-sm text-[var(--color-muted-foreground)]">{data.message}</p>
                <div className="flex flex-wrap gap-2">
                  <Button onClick={copyKey}>{copied ? '已复制' : '复制 API Key'}</Button>
                  <Button asChild variant="outline">
                    <Link to="/login">登录控制台</Link>
                  </Button>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </motion.div>
    </div>
  )
}
