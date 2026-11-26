import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Mail, Pencil, Plus } from 'lucide-react'
import { motion } from 'motion/react'
import {
  AgentConnectModal,
  ModalShell,
  agentConnectPrompt,
} from '@/components/AgentConnectModal'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch } from '@/lib/api'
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

type ModalKind = 'nickname' | 'bio' | 'create' | 'connect' | 'quota' | null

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
      if (!cancelled) setError(err instanceof Error ? err.message : '加载失败')
    })
    return () => {
      cancelled = true
    }
  }, [token, load])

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
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '保存失败'))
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
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '保存失败'))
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
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '保存失败'))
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
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '创建失败'))
      setBusy(false)
    }
  }

  async function retireInbox(box: Inbox) {
    if (!token) return
    if (!confirm(`确定注销 ${box.email}？地址将永久退役，无法再次创建同名邮箱。`)) {
      return
    }
    setError(null)
    setNotice(null)
    try {
      const step1 = await apiFetch<{ confirm_token: string; warning?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(box.inbox_id)}`,
        token,
        { method: 'DELETE' },
      )
      if (
        !confirm(
          `${step1.warning || '确认后将永久注销。'}\n\n再次确认注销 ${box.email}？`,
        )
      ) {
        return
      }
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(box.inbox_id)}?confirm_token=${encodeURIComponent(step1.confirm_token)}`,
        token,
        { method: 'DELETE' },
      )
      setNotice(`已注销 ${box.email}`)
      await load()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '注销失败'))
    }
  }

  const atCap =
    me != null && me.max_inboxes >= 0 && me.inbox_count >= me.max_inboxes

  return (
    <div className="w-full space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-[22px] font-semibold tracking-tight text-[#1f1f1f]">
          邮箱管理
        </h1>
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

      {me?.settings ? (
        <p className="text-sm text-[#8b919a]">
          主账号额度（{me.plan}）：每日发送 {me.settings.daily_send_limit ?? '—'} 封 · 存储{' '}
          {formatGiB(me.settings.storage_quota_bytes)} GiB · 每日新收件人{' '}
          {me.settings.daily_new_recipients_limit ?? '—'}
          （账号级）· 可在各邮箱间分配发送与存储，总和不超过主账号额度
        </p>
      ) : null}

      {error && !modal ? (
        <p className="text-sm text-[var(--color-destructive)]">{error}</p>
      ) : null}
      {notice ? <p className="text-sm text-emerald-700">{notice}</p> : null}

      {!me && inboxes.length === 0 ? (
        <p className="text-sm text-[var(--color-muted-foreground)]">加载中…</p>
      ) : inboxes.length === 0 ? (
        <Card>
          <CardContent className="p-10 text-center text-sm text-[var(--color-muted-foreground)]">
            还没有邮箱。点击右上角「新建邮箱」，或通过 Agent 一键接入开通。
          </CardContent>
        </Card>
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
                  <CardContent className="space-y-4 p-5 md:p-6">
                    <div className="flex items-center gap-2.5">
                      <Mail className="h-4 w-4 shrink-0 text-[#8b919a]" />
                      <span className="break-all text-[15px] font-semibold text-[#1f1f1f]">
                        {box.email}
                      </span>
                    </div>

                    <div className="space-y-3 text-[13px]">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="w-[4.5rem] shrink-0 text-[#8b919a]">
                          发信昵称：
                        </span>
                        <button
                          type="button"
                          onClick={() => openNick(box)}
                          className="group inline-flex max-w-full items-center gap-1.5 text-left text-[#1f1f1f] hover:text-[var(--color-primary)]"
                        >
                          <span className="truncate">{box.display_name || '未设置'}</span>
                          <Pencil className="h-3.5 w-3.5 shrink-0 opacity-40 group-hover:opacity-100" />
                        </button>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="w-[4.5rem] shrink-0 text-[#8b919a]">
                          身份简介：
                        </span>
                        <button
                          type="button"
                          onClick={() => openBio(box)}
                          className="group inline-flex max-w-full items-center gap-1.5 text-left hover:text-[var(--color-primary)]"
                        >
                          <span
                            className={
                              bio
                                ? 'truncate text-[#1f1f1f]'
                                : 'truncate text-[#8b919a]'
                            }
                          >
                            {bio || '介绍一下这个 Agent 吧'}
                          </span>
                          <Pencil className="h-3.5 w-3.5 shrink-0 opacity-40 group-hover:opacity-100" />
                        </button>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="w-[4.5rem] shrink-0 text-[#8b919a]">配额：</span>
                        <button
                          type="button"
                          onClick={() => openQuota(box)}
                          className="group inline-flex max-w-full items-center gap-1.5 text-left text-[#1f1f1f] hover:text-[var(--color-primary)]"
                        >
                          <span>
                            每日发送 {box.daily_send_limit ?? 50} 封 · 存储{' '}
                            {formatGiB(box.storage_quota_bytes)} GiB
                          </span>
                          <Pencil className="h-3.5 w-3.5 shrink-0 opacity-40 group-hover:opacity-100" />
                        </button>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className="w-[4.5rem] shrink-0 text-[#8b919a]">
                            接入工具：
                          </span>
                          <button
                            type="button"
                            onClick={() => openConnect(box)}
                            className="text-[var(--color-primary)] hover:underline"
                          >
                            去接入 Agent
                          </button>
                        </div>
                        <div className="flex items-center gap-4 text-xs text-[#8b919a]">
                          <span>创建时间：{formatDate(box.created_at)}</span>
                          <button
                            type="button"
                            onClick={() => retireInbox(box)}
                            className="hover:text-[var(--color-destructive)] hover:underline"
                          >
                            注销地址
                          </button>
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

      <AgentConnectModal
        open={modal === 'connect' && !!active}
        onClose={closeModal}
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
