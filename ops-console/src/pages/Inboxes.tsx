import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { ContextBar } from '@/components/ContextBar'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ListControls } from '@/components/ListControls'
import { apiFetch } from '@/lib/api'
import { formatDateTime, statusLabel } from '@/lib/format'
import { useAuthStore } from '@/store/auth'

type Inbox = {
  inbox_id: string
  email: string
  organization_id: string
  human_email?: string | null
  pod_id: string
  display_name: string | null
  status: string
  created_at: string
  updated_at: string
  message_count?: number
  api_key_count?: number
}

const PAGE = 20

export function InboxesPage() {
  const token = useAuthStore((s) => s.token)
  const [searchParams, setSearchParams] = useSearchParams()
  const orgId = searchParams.get('organization_id') || ''
  const podId = searchParams.get('pod_id') || ''
  const [rows, setRows] = useState<Inbox[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [selected, setSelected] = useState<Inbox | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const t = setTimeout(() => setQDebounced(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    setOffset(0)
    setSelected(null)
  }, [orgId, podId, qDebounced])

  const load = useCallback(async () => {
    if (!token) return
    setError(null)
    try {
      const params = new URLSearchParams({ limit: String(PAGE) })
      if (offset > 0) params.set('page_token', String(offset))
      if (qDebounced) params.set('q', qDebounced)
      if (orgId) params.set('organization_id', orgId)
      if (podId) params.set('pod_id', podId)
      const data = await apiFetch<{ inboxes: Inbox[]; count: number }>(
        `/v0/extensions/llmworld/ops/inboxes?${params}`,
        token,
      )
      setRows(data.inboxes)
      setTotal(data.count ?? data.inboxes.length)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    }
  }, [token, offset, orgId, podId, qDebounced])

  useEffect(() => {
    void load()
  }, [load])

  async function openInbox(id: string) {
    if (!token) return
    setError(null)
    try {
      const data = await apiFetch<Inbox>(
        `/v0/extensions/llmworld/ops/inboxes/${encodeURIComponent(id)}`,
        token,
      )
      setSelected(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载详情失败')
    }
  }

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
    if (podId) {
      crumbs.push({ label: `工作区 ${podId}` })
    }
    crumbs.push({ label: '业务邮箱' })
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">业务邮箱</h1>
        <p className="mt-1 text-sm text-[var(--color-muted-foreground)]">
          {orgId
            ? '当前为账号下钻结果；可用顶栏搜索跳到其他账号。'
            : '全局检索入口。查某账号下的邮箱请从账号详情进入。'}
        </p>
      </div>
      <ContextBar crumbs={crumbs} onClear={orgId ? clearContext : undefined} />
      {error ? <p className="text-sm text-[var(--color-destructive)]">{error}</p> : null}

      <Card>
        <CardHeader>
          <CardTitle>{orgId ? '该范围内的业务邮箱' : '全部业务邮箱'}</CardTitle>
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
            placeholder="搜索业务邮箱地址 / 显示名"
          />
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="pb-2 font-medium">业务邮箱</th>
                <th className="pb-2 font-medium">账号</th>
                <th className="pb-2 font-medium">工作区</th>
                <th className="pb-2 font-medium">状态</th>
                <th className="pb-2 font-medium">创建时间</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr
                  key={r.inbox_id}
                  className="cursor-pointer border-b border-[var(--color-border)] last:border-0 hover:bg-[var(--color-muted)]/50"
                  onClick={() => void openInbox(r.inbox_id)}
                >
                  <td className="py-2 font-mono text-xs">{r.email}</td>
                  <td className="py-2">
                    <Link
                      to={`/organizations/${encodeURIComponent(r.organization_id)}`}
                      className="font-mono text-xs text-[var(--color-primary)] hover:underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {r.organization_id}
                    </Link>
                  </td>
                  <td className="py-2 font-mono text-xs">{r.pod_id}</td>
                  <td className="py-2">
                    <Badge variant={r.status === 'active' ? 'success' : 'secondary'}>
                      {statusLabel(r.status)}
                    </Badge>
                  </td>
                  <td className="py-2 text-xs">{formatDateTime(r.created_at)}</td>
                </tr>
              ))}
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[var(--color-muted-foreground)]">
                    暂无数据
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {selected ? (
        <Card>
          <CardHeader>
            <CardTitle className="font-mono text-base">业务邮箱 · {selected.email}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm sm:grid-cols-2">
            <div>
              邮箱 ID：
              <span className="font-mono text-xs">{selected.inbox_id}</span>
            </div>
            <div>显示名：{selected.display_name || '—'}</div>
            <div>
              账号：
              <Link
                to={`/organizations/${encodeURIComponent(selected.organization_id)}`}
                className="ml-1 font-mono text-xs text-[var(--color-primary)] hover:underline"
              >
                {selected.organization_id}
              </Link>
            </div>
            <div>联系邮箱（验人）：{selected.human_email || '—'}</div>
            <div>
              工作区：
              <span className="font-mono text-xs">{selected.pod_id}</span>
            </div>
            <div>
              状态：
              <Badge
                className="ml-1"
                variant={selected.status === 'active' ? 'success' : 'secondary'}
              >
                {statusLabel(selected.status)}
              </Badge>
            </div>
            <div>消息数：{selected.message_count ?? '—'}</div>
            <div>API Key 数：{selected.api_key_count ?? '—'}</div>
            <div>创建：{formatDateTime(selected.created_at)}</div>
            <div>更新：{formatDateTime(selected.updated_at)}</div>
          </CardContent>
        </Card>
      ) : null}
    </motion.div>
  )
}
