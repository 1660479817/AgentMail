import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Mail, MoreHorizontal, Pencil, Plus } from 'lucide-react'
import { motion } from 'motion/react'
import {
  AgentConnectModal,
  ModalShell,
  agentConnectPrompt,
} from '@/components/AgentConnectModal'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch } from '@/lib/api'
import { humanizeError } from '@/lib/errors'
import { formatDate } from '@/lib/format'
import { useAuthStore } from '@/store/auth'

type Inbox = {
  inbox_id: string
  email: string
  display_name?: string | null
  status: string
  created_at: string
  bio?: string
  daily_send_limit?: number | null
  storage_quota_bytes?: number | null
  metadata?: { bio?: string; intro?: string; agent_connected?: boolean }
}

type Me = {
  email?: string | null
  plan: string
  settings: {
    message_retention_days: number
    max_inboxes: number
    daily_send_limit?: number
    storage_quota_bytes?: number
    daily_new_recipients_limit?: number
  }
  inbox_count: number
  max_inboxes: number
  mail_domain?: string
  base_url?: string
}

type ModalKind = 'nickname' | 'bio' | 'create' | 'connect' | 'quota' | 'retire' | null

function formatGiB(bytes?: number | null) {
  const n = Number(bytes || 0)
  if (n <= 0) return '0'
  return (n / (1024 * 1024 * 1024)).toFixed(n % (1024 * 1024 * 1024) === 0 ? 0 : 2)
}

function inboxBio(box: Inbox) {
  return box.bio || box.metadata?.bio || box.metadata?.intro || ''
}

export function MailboxesPage() {
  const token = useAuthStore((s) => s.token)
  const ownerEmail = useAuthStore((s) => s.email)
  const [searchParams, setSearchParams] = useSearchParams()
  const [inboxes, setInboxes] = useState<Inbox[]>([])
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [modal, setModal] = useState<ModalKind>(null)
  const [active, setActive] = useState<Inbox | null>(null)
  const [nickValue, setNickValue] = useState('')
  const [bioValue, setBioValue] = useState('')
  const [sendLimit, setSendLimit] = useState('50')
  const [storageGiB, setStorageGiB] = useState('1')
  const [newUser, setNewUser] = useState('')
  const [newNick, setNewNick] = useState('')
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null)
  const [retireToken, setRetireToken] = useState<string | null>(null)
  const [retireWarning, setRetireWarning] = useState<string | null>(null)

  const domain = me?.mail_domain || 'llmworld.net'
  const baseUrl = me?.base_url || 'https://mail.llmworld.net'

  const load = useCallback(async () => {
    if (!token) return
    const [boxes, profile] = await Promise.all([
      apiFetch<{ inboxes: Inbox[] }>('/v0/extensions/llmworld/owner/inboxes', token),
      apiFetch<Me>('/v0/extensions/llmworld/owner/me', token),
    ])
    setInboxes(boxes.inboxes || [])
    setMe(profile)
    window.dispatchEvent(new Event('owner-inboxes-changed'))
  }, [token])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    load().catch((err) => {
      if (!cancelled) setError(humanizeError(err, '加载失败'))
    })
    return () => {
      cancelled = true
    }
  }, [token, load])

  useEffect(() => {
    if (!menuOpenId) return
    const close = () => setMenuOpenId(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuOpenId])

  useEffect(() => {
    if (searchParams.get('new') === '1') {
      setNewUser('')
      setNewNick('')
      setModal('create')
      setError(null)
      searchParams.delete('new')
      setSearchParams(searchParams, { replace: true })
    }
  }, [searchParams, setSearchParams])

  function openNick(box: Inbox) {
    setActive(box)
    setNickValue(box.display_name || '')
    setModal('nickname')
    setError(null)
  }

  function openBio(box: Inbox) {
    setActive(box)
    setBioValue(inboxBio(box))
    setModal('bio')
    setError(null)
  }

  function openConnect(box: Inbox) {
    setActive(box)
    setModal('connect')
    setError(null)
  }

  function openQuota(box: Inbox) {
    setActive(box)
    setSendLimit(String(box.daily_send_limit ?? 50))
    setStorageGiB(formatGiB(box.storage_quota_bytes ?? 1024 * 1024 * 1024))
    setModal('quota')
    setError(null)
  }

  function openCreate() {
    setNewUser('')
    setNewNick('')
    setModal('create')
    setError(null)
  }

  function closeModal() {
    setModal(null)
    setActive(null)
    setBusy(false)
    setRetireToken(null)
    setRetireWarning(null)
  }

  async function saveNick() {
    if (!token || !active) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}`,
        token,
        { method: 'PATCH', body: JSON.stringify({ display_name: nickValue }) },
      )
      setNotice('发信昵称已更新')
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, '保存失败'))
      setBusy(false)
    }
  }

  async function saveBio() {
    if (!token || !active) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}`,
        token,
        { method: 'PATCH', body: JSON.stringify({ bio: bioValue }) },
      )
      setNotice('身份简介已更新')
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, '保存失败'))
      setBusy(false)
    }
  }

  async function saveQuota() {
    if (!token || !active) return
    const send = Number(sendLimit)
    const gib = Number(storageGiB)
    if (!Number.isFinite(send) || send < 0 || !Number.isInteger(send)) {
      setError('每日发送须为非负整数')
      return
    }
    if (!Number.isFinite(gib) || gib < 0) {
      setError('存储须为非负数（GiB）')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}`,
        token,
        {
          method: 'PATCH',
          body: JSON.stringify({
            daily_send_limit: send,
            storage_quota_bytes: Math.round(gib * 1024 * 1024 * 1024),
          }),
        },
      )
      setNotice('邮箱配额已更新')
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, '保存失败'))
      setBusy(false)
    }
  }

  async function createInbox() {
    if (!token) return
    const username = newUser.trim().toLowerCase()
    if (!username) {
      setError('请填写邮箱用户名')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await apiFetch<{ message?: string }>(
        '/v0/extensions/llmworld/owner/inboxes',
        token,
        {
          method: 'POST',
          body: JSON.stringify({
            username,
            display_name: newNick.trim() || undefined,
          }),
        },
      )
      setNotice(res.message || '邮箱已创建，请查收主人邮箱中的领取链接')
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, '创建失败'))
      setBusy(false)
    }
  }

  function openRetire(box: Inbox) {
    setActive(box)
    setRetireToken(null)
    setRetireWarning(null)
    setModal('retire')
    setError(null)
    setMenuOpenId(null)
  }

  async function retireStep1() {
    if (!token || !active) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const step1 = await apiFetch<{ confirm_token: string; warning?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}`,
        token,
        { method: 'DELETE' },
      )
      setRetireToken(step1.confirm_token)
      setRetireWarning(step1.warning || '确认后将永久注销，无法再次创建同名邮箱。')
      setBusy(false)
    } catch (err) {
      setError(humanizeError(err, '注销失败'))
      setBusy(false)
    }
  }

  async function retireStep2() {
    if (!token || !active || !retireToken) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}?confirm_token=${encodeURIComponent(retireToken)}`,
        token,
        { method: 'DELETE' },
      )
      setNotice(`已注销 ${active.email}`)
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, '注销失败'))
      setBusy(false)
    }
  }

  const atCap =
    me != null && me.max_inboxes >= 0 && me.inbox_count >= me.max_inboxes

  return (
    <div className="w-full space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-[#1f1f1f]">
            邮箱管理
          </h1>
          {me?.settings ? (
            <details className="mt-1 text-sm text-[#8b919a]">
              <summary className="cursor-pointer select-none hover:text-[#5c6675]">
                主账号额度（{me.plan}）：每日 {me.settings.daily_send_limit ?? '—'} 封 · 存储{' '}
                {formatGiB(me.settings.storage_quota_bytes)} GiB
              </summary>
              <p className="mt-1 max-w-2xl leading-relaxed">
                每日新收件人 {me.settings.daily_new_recipients_limit ?? '—'}（账号级）。发送与存储可在各邮箱间分配，总和不超过主账号额度。
              </p>
            </details>
          ) : null}
        </div>
        <Button
          variant="ink"
          onClick={openCreate}
          disabled={atCap}
          title={atCap ? '已达邮箱上限' : undefined}
        >
          <Plus className="h-4 w-4" />
          新建邮箱
        </Button>
      </div>

      {error && !modal ? <InlineError message={error} onRetry={() => load().catch((err) => setError(humanizeError(err)))} /> : null}
      {notice ? (
        <p className="rounded-xl bg-[#ecfdf5] px-4 py-3 text-sm text-emerald-700">{notice}</p>
      ) : null}

      {!me && inboxes.length === 0 ? (
        <PageSkeleton rows={2} />
      ) : inboxes.length === 0 ? (
        <EmptyState
          icon={<Mail className="h-6 w-6" />}
          title="还没有邮箱"
          description="新建一个 *@llmworld.net 地址，或通过 Agent 一键接入开通。"
          action={
            <Button variant="ink" size="sm" onClick={openCreate} disabled={atCap}>
              <Plus className="h-3.5 w-3.5" />
              新建邮箱
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {inboxes.map((box, i) => {
            const bio = inboxBio(box)
            return (
              <motion.div
                key={box.inbox_id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.04 }}
              >
                <Card className="overflow-hidden border-[#e8eaed] shadow-none">
                  <CardContent className="p-5 md:p-6">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#eef4ff] text-[var(--color-primary)]">
                        <Mail className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="break-all text-[16px] font-semibold text-[#1f1f1f]">
                              {box.email}
                            </div>
                            <button
                              type="button"
                              onClick={() => openNick(box)}
                              className="mt-0.5 inline-flex items-center gap-1 text-[15px] text-[#6b7280] hover:text-[var(--color-primary)]"
                            >
                              {box.display_name || '未设置昵称'}
                              <Pencil className="h-3 w-3 opacity-50" />
                            </button>
                          </div>
                          <div className="relative flex shrink-0 items-center gap-2">
                            <Button
                              variant="ink"
                              size="sm"
                              onClick={() => openConnect(box)}
                            >
                              接入 Agent
                            </Button>
                            <button
                              type="button"
                              className="rounded-lg p-2 text-[#8b919a] hover:bg-[#f0f1f3] hover:text-[#1f1f1f]"
                              aria-label="更多"
                              onClick={(e) => {
                                e.stopPropagation()
                                setMenuOpenId((id) =>
                                  id === box.inbox_id ? null : box.inbox_id,
                                )
                              }}
                            >
                              <MoreHorizontal className="h-4 w-4" />
                            </button>
                            {menuOpenId === box.inbox_id ? (
                              <div
                                className="absolute right-0 top-full z-10 mt-1 min-w-[140px] rounded-xl border border-[#e8eaed] bg-white py-1 shadow-lg"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <button
                                  type="button"
                                  className="block w-full px-3 py-2 text-left text-[15px] text-[#3c424d] hover:bg-[#f7f8fa]"
                                  onClick={() => openQuota(box)}
                                >
                                  调整配额
                                </button>
                                <button
                                  type="button"
                                  className="block w-full px-3 py-2 text-left text-[15px] text-[var(--color-destructive)] hover:bg-[#fef2f2]"
                                  onClick={() => openRetire(box)}
                                >
                                  注销地址
                                </button>
                              </div>
                            ) : null}
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => openBio(box)}
                          className="mt-3 block w-full rounded-xl bg-[#f7f8fa] px-3 py-2.5 text-left text-[15px] hover:bg-[#f0f1f3]"
                        >
                          <span className={bio ? 'text-[#1f1f1f]' : 'text-[#8b919a]'}>
                            {bio || '介绍一下这个 Agent 吧'}
                          </span>
                          <Pencil className="ml-1.5 inline h-3 w-3 text-[#b0b5bd]" />
                        </button>

                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openQuota(box)}
                            className="rounded-full bg-[#f0f1f3] px-2.5 py-1 text-[14px] text-[#5c6675] hover:bg-[#e4e7ec]"
                          >
                            {box.daily_send_limit ?? 50}/天 ·{' '}
                            {formatGiB(box.storage_quota_bytes)} GiB
                          </button>
                          <span className="text-[13px] text-[#b0b5bd]">
                            创建于 {formatDate(box.created_at)}
                          </span>
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            )
          })}
        </div>
      )}

      {modal === 'nickname' && active ? (
        <ModalShell
          title="修改发信昵称"
          desc="该昵称将作为发件人名称展示"
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <Label htmlFor="nick">发信昵称</Label>
          <Input
            id="nick"
            className="mt-1.5"
            value={nickValue}
            maxLength={64}
            onChange={(e) => setNickValue(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={saveNick} disabled={busy}>
              {busy ? '保存中…' : '保存'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'bio' && active ? (
        <ModalShell
          title="填写身份简介"
          desc="一句话介绍该 Agent 的身份与用途"
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <textarea
            className="min-h-[96px] w-full rounded-xl border border-[var(--color-border)] bg-white px-3 py-2 text-sm outline-none focus:border-[#1f1f1f]"
            placeholder="例如，我是全天候在线客服，你有任何问题都可以向我反馈。"
            value={bioValue}
            maxLength={50}
            onChange={(e) => setBioValue(e.target.value)}
          />
          <div className="mt-1 text-right text-xs text-[var(--color-muted-foreground)]">
            {bioValue.length}/50
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={saveBio} disabled={busy}>
              {busy ? '保存中…' : '保存'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'quota' && active ? (
        <ModalShell
          title="调整邮箱配额"
          desc="发送与存储从主账号额度中分配，各邮箱总和不可超过主账号上限。新收件人按主账号统一计数。"
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          {me?.settings ? (
            <p className="mb-3 text-xs text-[#8b919a]">
              主账号剩余可分配：每日发送约{' '}
              {Math.max(
                0,
                (me.settings.daily_send_limit ?? 0) -
                  inboxes.reduce(
                    (n, b) =>
                      n +
                      (b.inbox_id === active.inbox_id
                        ? 0
                        : Number(b.daily_send_limit ?? 0)),
                    0,
                  ),
              )}{' '}
              封 · 存储约{' '}
              {formatGiB(
                Math.max(
                  0,
                  (me.settings.storage_quota_bytes ?? 0) -
                    inboxes.reduce(
                      (n, b) =>
                        n +
                        (b.inbox_id === active.inbox_id
                          ? 0
                          : Number(b.storage_quota_bytes ?? 0)),
                      0,
                    ),
                ),
              )}{' '}
              GiB（不含本邮箱当前占用）
            </p>
          ) : null}
          <div className="space-y-3">
            <div>
              <Label htmlFor="send-limit">每日发送（封）</Label>
              <Input
                id="send-limit"
                type="number"
                min={0}
                step={1}
                className="mt-1.5"
                value={sendLimit}
                onChange={(e) => setSendLimit(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="storage-gib">存储（GiB）</Label>
              <Input
                id="storage-gib"
                type="number"
                min={0}
                step={0.1}
                className="mt-1.5"
                value={storageGiB}
                onChange={(e) => setStorageGiB(e.target.value)}
              />
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={saveQuota} disabled={busy}>
              {busy ? '保存中…' : '保存'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'create' ? (
        <ModalShell
          title="新建邮箱"
          desc={`将创建 *@${domain} 地址，领取链接发到主人邮箱。默认分配每日 50 封、1 GiB 存储（不超过主账号剩余额度）。`}
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <div className="space-y-3">
            <div>
              <Label htmlFor="user">用户名</Label>
              <div className="mt-1.5 flex items-center gap-2">
                <Input
                  id="user"
                  value={newUser}
                  onChange={(e) => setNewUser(e.target.value)}
                  placeholder="agent-name"
                  className="font-mono"
                />
                <span className="shrink-0 text-sm text-[var(--color-muted-foreground)]">
                  @{domain}
                </span>
              </div>
            </div>
            <div>
              <Label htmlFor="new-nick">发信昵称（可选）</Label>
              <Input
                id="new-nick"
                className="mt-1.5"
                value={newNick}
                onChange={(e) => setNewNick(e.target.value)}
                maxLength={64}
              />
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={createInbox} disabled={busy}>
              {busy ? '创建中…' : '创建'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'retire' && active ? (
        <ConfirmDialog
          open
          destructive
          busy={busy}
          title={retireToken ? '再次确认注销' : '注销邮箱地址'}
          description={
            retireToken
              ? `${retireWarning || '确认后将永久注销。'}\n\n即将注销 ${active.email}`
              : `确定注销 ${active.email}？地址将永久退役，无法再次创建同名邮箱。`
          }
          confirmLabel={retireToken ? '确认注销' : '继续'}
          onClose={closeModal}
          onConfirm={() => {
            if (retireToken) void retireStep2()
            else void retireStep1()
          }}
        />
      ) : null}

      <AgentConnectModal
        open={modal === 'connect' && !!active}
        onClose={closeModal}
        baseUrl={baseUrl}
        prompt={
          active
            ? agentConnectPrompt({
                baseUrl,
                ownerEmail: me?.email || ownerEmail,
                inboxEmail: active.email,
              })
            : ''
        }
      />
    </div>
  )
}
