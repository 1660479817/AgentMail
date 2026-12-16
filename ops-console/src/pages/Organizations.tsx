import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'motion/react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ListControls } from '@/components/ListControls'
import { apiFetch } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/store/auth'

type Org = {
  organization_id: string
  verified: boolean
  email?: string | null
  human_email?: string | null
  sample_inboxes?: string[] | null
  plan?: string | null
  max_inboxes?: number | null
  inbox_count: number
  created_at: string
  updated_at: string
}

function contactEmail(r: Org): string | null {
  return r.human_email || r.email || null
}

const PAGE = 20

export function OrganizationsPage() {
  const token = useAuthStore((s) => s.token)
  const navigate = useNavigate()
  const [rows, setRows] = useState<Org[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  /** Default on: hide OTP half-signups / harness orgs with no contact email. */
  const [onlyWithContact, setOnlyWithContact] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const t = setTimeout(() => setQDebounced(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    setOffset(0)
  }, [qDebounced, onlyWithContact])

  const load = useCallback(async () => {
    if (!token) return
    setError(null)
    try {
      const params = new URLSearchParams({ limit: String(PAGE) })
      if (offset > 0) params.set('page_token', String(offset))
      if (qDebounced) params.set('q', qDebounced)
      if (onlyWithContact) params.set('has_contact', 'true')
      const data = await apiFetch<{
        organizations: Org[]
        count: number
      }>(`/v0/extensions/llmworld/ops/organizations?${params}`, token)
      setRows(data.organizations)
      setTotal(data.count ?? data.organizations.length)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }, [token, offset, qDebounced, onlyWithContact])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">账号</h1>
        <p className="mt-1 text-sm text-[var(--color-muted-foreground)]">
          以联系邮箱识别账号；点行进入工作区、业务邮箱与密钥。联系邮箱用于验人，业务邮箱用于收发。
        </p>
      </div>
      {error ? <p className="text-sm text-[var(--color-destructive)]">{error}</p> : null}

      <Card>
        <CardHeader>
          <CardTitle>全部账号</CardTitle>
        </CardHeader>
        <CardContent>
          <ListControls
            showSearch
            q={q}
            onQ={setQ}
            total={total}
            limit={PAGE}
            offset={offset}
            onPrev={() => setOffset((o) => Math.max(0, o - PAGE))}
            onNext={() => setOffset((o) => o + PAGE)}
            placeholder="搜索联系邮箱 / 账号 ID"
          />
          <label className="mb-3 flex cursor-pointer items-center gap-2 text-xs text-[var(--color-muted-foreground)]">
            <input
              type="checkbox"
              className="rounded border-[var(--color-border)]"
              checked={onlyWithContact}
              onChange={(e) => setOnlyWithContact(e.target.checked)}
            />
            仅显示已绑联系邮箱（隐藏旧 OTP 半开户 / 测试号）
          </label>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="pb-2 font-medium">联系邮箱</th>
                <th className="pb-2 font-medium">已验证</th>
                <th className="pb-2 font-medium">额度方案</th>
                <th className="pb-2 font-medium">业务邮箱</th>
                <th className="pb-2 font-medium">账号 ID</th>
                <th className="pb-2 font-medium">创建时间</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const email = contactEmail(r)
                const samples = (r.sample_inboxes || []).filter(Boolean)
                return (
                  <tr
                    key={r.organization_id}
                    className="cursor-pointer border-b border-[var(--color-border)] last:border-0 hover:bg-[var(--color-muted)]/50"
                    onClick={() =>
                      navigate(`/organizations/${encodeURIComponent(r.organization_id)}`)
                    }
                  >
                    <td className="py-2">
                      <Link
                        to={`/organizations/${encodeURIComponent(r.organization_id)}`}
                        className="text-sm text-[var(--color-primary)] hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {email || (
                          <span className="text-[var(--color-muted-foreground)] no-underline">
                            无联系邮箱
                          </span>
                        )}
                      </Link>
                      {!email && samples.length > 0 ? (
                        <div className="mt-0.5 text-[11px] text-[var(--color-muted-foreground)]">
                          业务：{samples.slice(0, 2).join(' · ')}
                          {samples.length > 2 ? ' …' : ''}
                        </div>
                      ) : null}
                      {!email && samples.length === 0 ? (
                        <div className="mt-0.5 text-[11px] text-[var(--color-muted-foreground)]">
                          半开户 / 平台号
                        </div>
                      ) : null}
                    </td>
                    <td className="py-2">
                      <Badge variant={r.verified ? 'success' : 'secondary'}>
                        {r.verified ? '是' : '否'}
                      </Badge>
                    </td>
                    <td className="py-2 text-xs">{r.plan || 'default'}</td>
                    <td className="py-2 tabular-nums">
                      {r.inbox_count}
                      {r.max_inboxes != null ? (
                        <span className="text-[var(--color-muted-foreground)]">
                          {' '}
                          / {r.max_inboxes}
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2 font-mono text-[11px] text-[var(--color-muted-foreground)]">
                      {r.organization_id}
                    </td>
                    <td className="py-2 text-xs">{formatDateTime(r.created_at)}</td>
                  </tr>
                )
              })}
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-[var(--color-muted-foreground)]">
                    暂无数据
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </motion.div>
  )
}
