import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { AgentConnectModal, agentConnectPrompt } from '@/components/AgentConnectModal'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { apiFetch } from '@/lib/api'
import { humanizeError } from '@/lib/errors'
import { formatRelativeTime, statusLabel } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

type InboxDetail = {
  inbox_id: string
  email: string
  display_name?: string | null
  status: string
  created_at: string
  bio?: string
  metadata?: { agent_connected?: boolean }
  send_quota: {
    day: string
    limit: number
    sent: number
    remaining: number
    new_recipients_limit: number
    new_recipients_used: number
  }
  storage?: { used_bytes: number; quota_bytes: number }
  api_key?: {
    api_key_id?: string | null
    prefix: string
    enabled: boolean
    configured?: boolean
  } | null
}

type MessageRow = {
  message_id: string
  body_crypto?: string
  preview?: string
  subject?: string | null
  from?: string | null
  to?: string[] | null
  timestamp: string
  labels?: string[]
  direction?: string
  delivery_status?: string | null
  attachments?: Array<{ attachment_id?: string; filename?: string }> | null
}

type MsgPage = {
  messages: MessageRow[]
  total: number
  limit: number
  offset: number
  has_more: boolean
  direction: string
}

type Me = {
  email?: string | null
  base_url?: string
}

function formatBytes(n: number) {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

function formatAddrs(addrs?: string[] | null) {
  const list = addrs || []
  if (!list.length) return '—'
  return list.length <= 2 ? list.join(', ') : `${list.slice(0, 2).join(', ')} 等 ${list.length} 人`
}

function attachmentCount(m: MessageRow) {
  return Array.isArray(m.attachments) ? m.attachments.length : 0
}

function isE2e(m: MessageRow) {
  return m.body_crypto === 'e2e' || m.preview === '[e2e encrypted]'
}

function previewText(m: MessageRow) {
  if (isE2e(m)) return '端到端密文，请在 Agent 侧查看'
  const p = (m.preview || '').trim()
  if (!p || p === '[e2e encrypted]') return ''
  return p.length > 140 ? `${p.slice(0, 140)}…` : p
}

export function InboxDetailPage() {
  const { inboxId = '' } = useParams()
  const token = useAuthStore((s) => s.token)
  const ownerEmail = useAuthStore((s) => s.email)
  const [inbox, setInbox] = useState<InboxDetail | null>(null)
  const [me, setMe] = useState<Me | null>(null)
  const [tab, setTab] = useState<'inbound' | 'outbound'>('inbound')
  const [page, setPage] = useState<MsgPage | null>(null)
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [reclaiming, setReclaiming] = useState(false)
  const [reclaimOpen, setReclaimOpen] = useState(false)
  const [connectOpen, setConnectOpen] = useState(false)
  const pageSize = 20

  const loadInbox = useCallback(async () => {
    if (!token || !inboxId) return
    const id = encodeURIComponent(inboxId)
    const [d, profile] = await Promise.all([
      apiFetch<InboxDetail>(`/v0/extensions/llmworld/owner/inboxes/${id}`, token),
      apiFetch<Me>('/v0/extensions/llmworld/owner/me', token),
    ])
    setInbox(d)
    setMe(profile)
  }, [token, inboxId])

  const loadMessages = useCallback(async () => {
    if (!token || !inboxId) return
    const id = encodeURIComponent(inboxId)
    const d = await apiFetch<MsgPage>(
      `/v0/extensions/llmworld/owner/inboxes/${id}/messages?direction=${tab}&limit=${pageSize}&offset=${offset}`,
      token,
    )
    setPage(d)
  }, [token, inboxId, tab, offset])

  useEffect(() => {
    let cancelled = false
    setError(null)
    setOffset(0)
    ;(async () => {
      try {
        await loadInbox()
      } catch (err) {
        if (!cancelled) setError(humanizeError(err, '加载失败'))
      }
    })()
    return () => {
      cancelled = true
    }
  }, [loadInbox])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        await loadMessages()
      } catch (err) {
        if (!cancelled) setError(humanizeError(err, '加载消息失败'))
      }
    })()
    return () => {
      cancelled = true
    }
  }, [loadMessages])

  async function onReclaim() {
    if (!token || !inbox) return
    setReclaiming(true)
    setError(null)
    setNotice(null)
    try {
      const res = await apiFetch<{ message: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}/reclaim`,
        token,
        { method: 'POST' },
      )
      setNotice(res.message)
      setReclaimOpen(false)
      await loadInbox()
    } catch (err) {
      setError(humanizeError(err, '重新领取失败'))
    } finally {
      setReclaiming(false)
    }
  }

  if (error && !inbox) {
    return (
      <InlineError
        message={error}
        onRetry={() => {
          setError(null)
          loadInbox().catch((err) => setError(humanizeError(err, '加载失败')))
        }}
      />
    )
  }
  if (!inbox) {
    return <PageSkeleton rows={2} />
  }

  const q = inbox.send_quota
  const storage = inbox.storage
  const hasKey = Boolean(inbox.api_key?.prefix || inbox.api_key?.configured)

  return (
    <div className="flex h-full min-h-[calc(100vh-3.5rem)] w-full flex-col gap-4">
      {error ? <InlineError message={error} /> : null}
      {notice ? (
        <p className="rounded-xl bg-[#ecfdf5] px-4 py-3 text-sm text-emerald-700">{notice}</p>
      ) : null}

      <Card className="shrink-0 border-[#e8eaed] shadow-none">
        <CardContent className="p-5 md:px-6 md:py-5">
          <div className="flex flex-wrap items-start justify-between gap-5">
            <div className="min-w-0 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="break-all text-lg font-semibold text-[#1f1f1f] md:text-xl">
                  {inbox.email}
                </h1>
                {inbox.display_name ? (
                  <span className="rounded-md bg-[#f0f1f3] px-2 py-0.5 text-xs text-[#6b7280]">
                    {inbox.display_name}
                  </span>
                ) : null}
                {inbox.status !== 'active' ? (
                  <Badge variant="secondary">{statusLabel(inbox.status)}</Badge>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-8 text-sm">
                <div>
                  <div className="text-[15px] text-[#8b919a]">今日发信（本邮箱）</div>
                  <div className="mt-0.5 text-lg font-semibold tabular-nums text-[#1f1f1f]">
                    {q.sent}
                    <span className="text-sm font-normal text-[#8b919a]"> / {q.limit}</span>
                  </div>
                </div>
                <div>
                  <div className="text-[15px] text-[#8b919a]">今日新收件人（账号）</div>
                  <div className="mt-0.5 text-lg font-semibold tabular-nums text-[#1f1f1f]">
                    {q.new_recipients_used}
                    <span className="text-sm font-normal text-[#8b919a]">
                      {' '}
                      / {q.new_recipients_limit}
                    </span>
                  </div>
                </div>
                <div>
                  <div className="text-[15px] text-[#8b919a]">已用容量（本邮箱）</div>
                  <div className="mt-0.5 text-lg font-semibold tabular-nums text-[#1f1f1f]">
                    {formatBytes(storage?.used_bytes || 0)}
                    <span className="text-sm font-normal text-[#8b919a]">
                      {' '}
                      / {formatBytes(storage?.quota_bytes || 0)}
                    </span>
                  </div>
                </div>
              </div>
              {hasKey ? (
                <p className="font-mono text-[14px] text-[#8b919a]">
                  API Key 前缀 {inbox.api_key!.prefix}…
                  <button
                    type="button"
                    className="ml-2 font-sans text-[var(--color-primary)] hover:underline"
                    disabled={reclaiming}
                    onClick={() => setReclaimOpen(true)}
                  >
                    重新领取
                  </button>
                </p>
              ) : (
                <p className="text-[14px] text-[#8b919a]">
                  尚无凭证
                  <button
                    type="button"
                    className="ml-2 text-[var(--color-primary)] hover:underline"
                    disabled={reclaiming}
                    onClick={() => setReclaimOpen(true)}
                  >
                    签发 API Key
                  </button>
                </p>
              )}
            </div>
            <Button variant="ink" className="h-9 px-5" onClick={() => setConnectOpen(true)}>
              接入 Agent
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card className="flex min-h-0 flex-1 flex-col border-[#e8eaed] shadow-none">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-[#ebecef] px-5 pt-1">
          {(
            [
              ['inbound', '收信'],
              ['outbound', '发信'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setTab(key)
                setOffset(0)
                setPage(null)
              }}
              className={cn(
                'border-b-2 px-0.5 py-3 text-[16px] font-medium transition-colors',
                tab === key
                  ? 'border-[#1f1f1f] text-[#1f1f1f]'
                  : 'border-transparent text-[#8b919a] hover:text-[#1f1f1f]',
              )}
            >
              {label}
            </button>
          ))}
          {page ? (
            <span className="ml-auto text-[15px] text-[#8b919a]">共 {page.total} 条</span>
          ) : null}
        </div>

        <CardContent className="min-h-0 flex-1 overflow-auto p-0">
          {!page ? (
            <div className="p-5">
              <PageSkeleton rows={3} />
            </div>
          ) : page.messages.length === 0 ? (
            <EmptyState
              className="m-5 border-0 shadow-none"
              icon={<span className="text-2xl">✉</span>}
              title={tab === 'inbound' ? '暂无收信' : '暂无发信'}
              description="有收发记录后会显示在这里。"
            />
          ) : (
            <ul className="divide-y divide-[#f0f1f3]">
              {page.messages.map((m, i) => {
                const nAtt = attachmentCount(m)
                const preview = previewText(m)
                return (
                  <motion.li
                    key={m.message_id}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: Math.min(i, 8) * 0.02 }}
                    className="px-5 py-4"
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <div className="min-w-0 text-[16px] font-medium text-[#1f1f1f]">
                        {m.subject || '(无主题)'}
                        {isE2e(m) ? (
                          <span className="ml-2 inline-block rounded bg-[#eef0f3] px-1.5 py-0.5 text-[13px] font-normal text-[#6b7280]">
                            e2e
                          </span>
                        ) : null}
                      </div>
                      <div className="shrink-0 text-[15px] text-[#8b919a]">
                        {formatRelativeTime(m.timestamp)}
                        {m.delivery_status ? ` · ${m.delivery_status}` : ''}
                      </div>
                    </div>
                    {preview ? (
                      <p className="mt-1.5 line-clamp-2 text-[16px] leading-relaxed text-[#5c6675]">
                        {preview}
                      </p>
                    ) : null}
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[15px] text-[#8b919a]">
                      <span>
                        发件人{' '}
                        <span className="text-[#4b5563]">{m.from || '—'}</span>
                      </span>
                      <span>
                        收件人{' '}
                        <span className="text-[#4b5563]">{formatAddrs(m.to)}</span>
                      </span>
                      <span>
                        附件{' '}
                        <span className="tabular-nums text-[#4b5563]">
                          {nAtt > 0 ? `${nAtt} 个` : '无'}
                        </span>
                      </span>
                    </div>
                  </motion.li>
                )
              })}
            </ul>
          )}
        </CardContent>
        {page && page.total > pageSize ? (
          <div className="flex items-center justify-between border-t border-[#ebecef] px-5 py-3">
            <Button
              size="sm"
              variant="outline"
              disabled={offset <= 0}
              onClick={() => setOffset((o) => Math.max(0, o - pageSize))}
            >
              上一页
            </Button>
            <span className="text-[15px] text-[#8b919a]">
              {offset + 1}–{Math.min(offset + pageSize, page.total)} / {page.total}
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={!page.has_more}
              onClick={() => setOffset((o) => o + pageSize)}
            >
              下一页
            </Button>
          </div>
        ) : null}
      </Card>

      <ConfirmDialog
        open={reclaimOpen}
        title={hasKey ? '重新领取 API Key' : '签发 API Key'}
        description="将签发新的 API Key 并发送到主人邮箱；旧的邮箱级 Key 会立即失效。"
        confirmLabel={hasKey ? '重新领取' : '签发'}
        busy={reclaiming}
        onClose={() => setReclaimOpen(false)}
        onConfirm={onReclaim}
      />

      <AgentConnectModal
        open={connectOpen}
        onClose={() => setConnectOpen(false)}
        baseUrl={me?.base_url}
        prompt={agentConnectPrompt({
          baseUrl: me?.base_url,
          ownerEmail: me?.email || ownerEmail,
          inboxEmail: inbox.email,
        })}
      />
    </div>
  )
}
