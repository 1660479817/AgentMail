import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { apiFetch } from '@/lib/api'
import { formatDateTime, statusLabel } from '@/lib/format'
import { scopeLabel, scopeOf } from '@/lib/labels'
import { useAuthStore } from '@/store/auth'

type Pod = {
  pod_id: string
  name: string
  client_id: string | null
  inbox_count: number
  api_key_count: number
  created_at: string
}

type Inbox = {
  inbox_id: string
  email: string
  pod_id: string
  status: string
  created_at: string
}

type ApiKey = {
  api_key_id: string
  name: string
  prefix: string
  scope?: string
  pod_id: string | null
  inbox_id: string | null
  unrestricted: boolean
  enabled: boolean
  created_at: string
}

type OrgDetail = {
  organization_id: string
  verified: boolean
  email?: string | null
  human_email?: string | null
  plan?: string | null
  max_inboxes?: number | null
  mail_domain?: string | null
  inbox_count: number
  api_key_count: number
  pods?: Pod[]
  inboxes?: Inbox[]
  api_keys?: ApiKey[]
  created_at: string
  updated_at: string
}

function podDisplayName(name: string | null | undefined) {
  if (!name || name === 'default') return '默认工作区'
  return name
}

export function OrganizationDetailPage() {
  const { organizationId = '' } = useParams()
  const token = useAuthStore((s) => s.token)
  const [data, setData] = useState<OrgDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [activePodId, setActivePodId] = useState<string | null>(null)

  useEffect(() => {
    if (!token || !organizationId) return
    let cancelled = false
    ;(async () => {
      try {
        const d = await apiFetch<OrgDetail>(
          `/v0/extensions/llmworld/ops/organizations/${encodeURIComponent(organizationId)}`,
          token,
        )
        if (!cancelled) {
          setData(d)
          const pods = d.pods ?? []
          setActivePodId(pods[0]?.pod_id ?? null)
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载失败')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [token, organizationId])

  const pods = data?.pods ?? []
  const inboxes = data?.inboxes ?? []
  const apiKeys = data?.api_keys ?? []

  const filteredInboxes = useMemo(() => {
    if (!activePodId) return inboxes
    return inboxes.filter((b) => b.pod_id === activePodId)
  }, [inboxes, activePodId])

  const activePod = pods.find((p) => p.pod_id === activePodId) ?? null

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="space-y-6"
    >
      <div>
        <Link
          to="/organizations"
          className="text-sm text-[var(--color-primary)] hover:underline"
        >
          ← 返回账号列表
        </Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">
          {data ? data.human_email || data.email || '账号详情' : '账号详情'}
        </h1>
        <p className="mt-1 font-mono text-sm text-[var(--color-muted-foreground)]">
          {organizationId}
        </p>
      </div>
      {error ? <p className="text-sm text-[var(--color-destructive)]">{error}</p> : null}
      {!data && !error ? (
        <p className="text-sm text-[var(--color-muted-foreground)]">加载中…</p>
      ) : null}

      {data ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle>概要</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm sm:grid-cols-2">
              <div>
                联系邮箱（验人用）：
                <span className="ml-1">{data.human_email || data.email || '—'}</span>
              </div>
              <div>
                已验证：
                <Badge
                  className="ml-1"
                  variant={data.verified ? 'success' : 'secondary'}
                >
                  {data.verified ? '是' : '否'}
                </Badge>
              </div>
              <div>额度方案：{data.plan || 'default'}</div>
              <div>
                平台域名：@{data.mail_domain || 'llmworld.net'}
                <span className="ml-1 text-xs text-[var(--color-muted-foreground)]">
                  （自定义域名未开放）
                </span>
              </div>
              <div>工作区：{pods.length}</div>
              <div>
                业务邮箱：{data.inbox_count}
                {data.max_inboxes != null ? ` / 上限 ${data.max_inboxes}` : ''}
              </div>
              <div>密钥：{data.api_key_count}</div>
              <div>创建：{formatDateTime(data.created_at)}</div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>工作区</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-3 text-xs text-[var(--color-muted-foreground)]">
                点选工作区后，下方业务邮箱按该工作区筛选。
              </p>
              {pods.length === 0 ? (
                <p className="text-sm text-[var(--color-muted-foreground)]">无工作区</p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
                    <tr>
                      <th className="pb-2 font-medium">名称</th>
                      <th className="pb-2 font-medium">工作区 ID</th>
                      <th className="pb-2 font-medium">业务邮箱</th>
                      <th className="pb-2 font-medium">工作区级密钥</th>
                      <th className="pb-2 font-medium">创建</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pods.map((p) => {
                      const selected = p.pod_id === activePodId
                      return (
                        <tr
                          key={p.pod_id}
                          className={`cursor-pointer border-b border-[var(--color-border)] last:border-0 ${
                            selected ? 'bg-[var(--color-accent)]/40' : 'hover:bg-[var(--color-muted)]/50'
                          }`}
                          onClick={() => setActivePodId(p.pod_id)}
                        >
                          <td className="py-2 font-medium">{podDisplayName(p.name)}</td>
                          <td className="py-2 font-mono text-xs">{p.pod_id}</td>
                          <td className="py-2 tabular-nums">{p.inbox_count}</td>
                          <td className="py-2 tabular-nums">{p.api_key_count}</td>
                          <td className="py-2 text-xs">{formatDateTime(p.created_at)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                业务邮箱
                {activePod ? (
                  <span className="ml-2 text-sm font-normal text-[var(--color-muted-foreground)]">
                    · {podDisplayName(activePod.name)}
                  </span>
                ) : null}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-3 text-xs text-[var(--color-muted-foreground)]">
                可收发的地址（如 @llmworld.net），不是上面的联系邮箱。
              </p>
              {filteredInboxes.length === 0 ? (
                <p className="text-sm text-[var(--color-muted-foreground)]">
                  {activePodId ? '该工作区下暂无业务邮箱' : '无业务邮箱'}
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
                    <tr>
                      <th className="pb-2 font-medium">业务邮箱</th>
                      <th className="pb-2 font-medium">状态</th>
                      <th className="pb-2 font-medium">创建</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredInboxes.map((b) => (
                      <tr
                        key={b.inbox_id}
                        className="border-b border-[var(--color-border)] last:border-0"
                      >
                        <td className="py-2 font-mono text-xs">{b.email}</td>
                        <td className="py-2">
                          <Badge variant={b.status === 'active' ? 'success' : 'secondary'}>
                            {statusLabel(b.status)}
                          </Badge>
                        </td>
                        <td className="py-2 text-xs">{formatDateTime(b.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>密钥</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-3 text-xs text-[var(--color-muted-foreground)]">
                密钥按范围归属（账号 / 工作区 / 邮箱），不是自然人账号；仅显示前缀。
              </p>
              {apiKeys.length === 0 ? (
                <p className="text-sm text-[var(--color-muted-foreground)]">无密钥</p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
                    <tr>
                      <th className="pb-2 font-medium">名称</th>
                      <th className="pb-2 font-medium">前缀</th>
                      <th className="pb-2 font-medium">范围</th>
                      <th className="pb-2 font-medium">绑定</th>
                      <th className="pb-2 font-medium">状态</th>
                      <th className="pb-2 font-medium">创建</th>
                    </tr>
                  </thead>
                  <tbody>
                    {apiKeys.map((k) => {
                      const sc = scopeOf(k)
                      return (
                        <tr
                          key={k.api_key_id}
                          className="border-b border-[var(--color-border)] last:border-0"
                        >
                          <td className="py-2">{k.name}</td>
                          <td className="py-2 font-mono text-xs">{k.prefix}…</td>
                          <td className="py-2">
                            <Badge variant="secondary">{scopeLabel(sc)}</Badge>
                          </td>
                          <td className="py-2 font-mono text-xs">
                            {k.inbox_id || k.pod_id || '—'}
                          </td>
                          <td className="py-2">
                            <Badge variant={k.enabled ? 'success' : 'danger'}>
                              {k.enabled ? '启用' : '停用'}
                            </Badge>
                          </td>
                          <td className="py-2 text-xs">{formatDateTime(k.created_at)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </motion.div>
  )
}
