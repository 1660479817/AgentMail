import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { ContextBar } from '@/components/ContextBar'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ListControls } from '@/components/ListControls'
import { apiFetch } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { scopeLabel, scopeOf } from '@/lib/labels'
import { useAuthStore } from '@/store/auth'

type ApiKeyRow = {
  api_key_id: string
  organization_id: string
  pod_id: string | null
  inbox_id: string | null
  name: string
  prefix: string
  scope?: string
  unrestricted: boolean
  enabled: boolean
  expires_at: string | null
  created_at: string
}

const PAGE = 20

export function ApiKeysPage() {
  const token = useAuthStore((s) => s.token)
  const [searchParams, setSearchParams] = useSearchParams()
  const orgId = searchParams.get('organization_id') || ''
  const [rows, setRows] = useState<ApiKeyRow[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const t = setTimeout(() => setQDebounced(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    setOffset(0)
  }, [orgId, qDebounced])

  const load = useCallback(async () => {
    if (!token) return
    setError(null)
    try {
      const params = new URLSearchParams({ limit: String(PAGE) })
      if (offset > 0) params.set('page_token', String(offset))
      if (qDebounced) params.set('q', qDebounced)
      if (orgId) params.set('organization_id', orgId)
      const data = await apiFetch<{ api_keys: ApiKeyRow[]; count: number }>(
        `/v0/extensions/llmworld/ops/api-keys?${params}`,
        token,
      )
      setRows(data.api_keys)
      setTotal(data.count ?? data.api_keys.length)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }, [token, offset, orgId, qDebounced])

  useEffect(() => {
    void load()
  }, [load])

  function clearContext() {
    setSearchParams({}, { replace: true })
  }

  const crumbs = []
  if (orgId) {
    crumbs.push({ label: '账号', to: '/organizations' })
    crumbs.push({
      label: orgId,
      to: `/organizations/${encodeURIComponent(orgId)}`,
    })
    crumbs.push({ label: '密钥' })
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">API Keys</h1>
        <p className="mt-1 text-sm text-[var(--color-muted-foreground)]">
          {orgId
            ? '当前为账号下钻结果。密钥按范围归属，不是自然人。'
            : '全局检索入口。查某账号的密钥请从账号详情进入；仅显示前缀。'}
        </p>
      </div>
      <ContextBar crumbs={crumbs} onClear={orgId ? clearContext : undefined} />
      {error ? <p className="text-sm text-[var(--color-destructive)]">{error}</p> : null}

      <Card>
        <CardHeader>
          <CardTitle>{orgId ? '该账号下的密钥' : '全部密钥'}</CardTitle>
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
            placeholder="搜索名称 / 前缀"
          />
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="pb-2 font-medium">名称</th>
                <th className="pb-2 font-medium">前缀</th>
                <th className="pb-2 font-medium">归属账号</th>
                <th className="pb-2 font-medium">范围</th>
                <th className="pb-2 font-medium">绑定工作区/邮箱</th>
                <th className="pb-2 font-medium">状态</th>
                <th className="pb-2 font-medium">创建时间</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const sc = scopeOf(r)
                return (
                  <tr
                    key={r.api_key_id}
                    className="border-b border-[var(--color-border)] last:border-0"
                  >
                    <td className="py-2">{r.name}</td>
                    <td className="py-2 font-mono text-xs">{r.prefix}…</td>
                    <td className="py-2">
                      <Link
                        to={`/organizations/${encodeURIComponent(r.organization_id)}`}
                        className="font-mono text-xs text-[var(--color-primary)] hover:underline"
                      >
                        {r.organization_id}
                      </Link>
                    </td>
                    <td className="py-2">
                      <Badge variant="secondary">{scopeLabel(sc)}</Badge>
                    </td>
                    <td className="py-2 font-mono text-xs">
                      {r.inbox_id || r.pod_id || '—'}
                    </td>
                    <td className="py-2">
                      <Badge variant={r.enabled ? 'success' : 'danger'}>
                        {r.enabled ? '启用' : '停用'}
                      </Badge>
                    </td>
                    <td className="py-2 text-xs">{formatDateTime(r.created_at)}</td>
                  </tr>
                )
              })}
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-[var(--color-muted-foreground)]">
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
