import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { motion } from 'motion/react'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/store/auth'

export function LoginPage() {
  const token = useAuthStore((s) => s.token)
  const setToken = useAuthStore((s) => s.setToken)
  const [value, setValue] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (token) return <Navigate to="/" replace />

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const t = value.trim()
    if (!t) {
      setError('请粘贴平台 Token')
      return
    }
    setLoading(true)
    try {
      await apiFetch('/v0/extensions/llmworld/ops/health', null)
      await apiFetch('/v0/extensions/llmworld/ops/organizations?limit=1', t)
      setToken(t)
    } catch (err) {
      const status = (err as { status?: number }).status
      const payload = (err as { payload?: { code?: string; message?: string } }).payload
      if (status === 403) {
        setError(
          payload?.message ||
            '这是邮箱 Token，不能进运营台；请用平台运营 Token（无限制 API Key）',
        )
      } else if (status === 401) {
        setError('Token 无效')
      } else {
        setError(err instanceof Error ? err.message : '登录失败')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--color-background)] p-6">
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
        className="w-full max-w-md"
      >
        <Card>
          <CardHeader>
            <CardTitle className="text-[var(--color-primary)]">llmworld 运营台</CardTitle>
            <CardDescription>
              粘贴运营用的平台 Token。开户信里给 Agent 的邮箱 Token 不能登录本台。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-4" onSubmit={onSubmit}>
              <div className="space-y-2">
                <Label htmlFor="token">平台 Token</Label>
                <Input
                  id="token"
                  type="password"
                  autoComplete="off"
                  placeholder="粘贴 Token"
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                />
              </div>
              {error ? (
                <p className="text-sm text-[var(--color-destructive)]">{error}</p>
              ) : null}
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? '校验中…' : '进入控制台'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  )
}
