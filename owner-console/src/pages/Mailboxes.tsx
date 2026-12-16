import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Mail, MoreHorizontal, Pencil, Plus } from 'lucide-react'
import { motion } from 'motion/react'
import { AgentConnectModal, ModalShell } from '@/components/AgentConnectModal'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { PageHeader } from '@/components/PageHeader'
import { toast } from '@/components/Toast'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { fill, useConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { apiFetch } from '@/lib/api'
import { humanizeError } from '@/lib/errors'
import { formatDate, formatZonedTitle } from '@/lib/format'
import { accountQuota, canKeepZero, isUnlimited, quotaEditIssue } from '@/lib/quota'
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

type ModalKind = 'nickname' | 'create' | 'connect' | 'quota' | 'retire' | 'reclaim' | null

function planName(plan: string, lang: 'en' | 'zh') {
  const key = (plan || 'default').toLowerCase()
  if (lang === 'zh') {
    if (key === 'pro') return 'Pro'
    if (key === 'custom') return '定制'
    return '标准'
  }
  if (key === 'pro') return 'Pro'
  if (key === 'custom') return 'Custom'
  return 'Standard'
}

function formatGiB(bytes?: number | null) {
  const n = Number(bytes || 0)
  if (n <= 0) return '0'
  return (n / (1024 * 1024 * 1024)).toFixed(n % (1024 * 1024 * 1024) === 0 ? 0 : 2)
}

export function MailboxesPage() {
  const token = useAuthStore((s) => s.token)
  const ownerEmail = useAuthStore((s) => s.email)
  const t = useConsoleCopy()
  const { lang } = useLang()
  const [searchParams, setSearchParams] = useSearchParams()
  const [inboxes, setInboxes] = useState<Inbox[]>([])
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [reclaiming, setReclaiming] = useState(false)

  const [modal, setModal] = useState<ModalKind>(null)
  const [active, setActive] = useState<Inbox | null>(null)
  const [nickValue, setNickValue] = useState('')
  const [sendLimit, setSendLimit] = useState('50')
  const [storageGiB, setStorageGiB] = useState('1')
  const [newUser, setNewUser] = useState('')
  const [newNick, setNewNick] = useState('')
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null)
  const [retireToken, setRetireToken] = useState<string | null>(null)
  const [retireWarning, setRetireWarning] = useState<string | null>(null)
  const [revealedKey, setRevealedKey] = useState<string | null>(null)

  const domain = me?.mail_domain || 'llmworld.net'
  const baseUrl = me?.base_url || 'https://agentmail.llmworld.net'

  const pool = accountQuota({
    accountSend: me?.settings?.daily_send_limit,
    accountStorage: me?.settings?.storage_quota_bytes,
    inboxes,
    maxInboxes: me?.max_inboxes,
    inboxCount: me?.inbox_count,
  })
  // Facts live in the summary; the hint is one prioritized next step.
  // Inbox count full → only retire. Unlimited send/storage is not "used up".
  const createBlockHint = (() => {
    if (pool.atCap) return t.mailboxes.createBlockedInboxCap
    if (pool.sendShort && pool.storageShort) return t.mailboxes.createBlockedSendAndStorage
    if (pool.sendShort) return t.mailboxes.createBlockedSend
    if (pool.storageShort) return t.mailboxes.createBlockedStorage
    return null
  })()
  const createBlocked = createBlockHint != null
  const sendQuotaLabel = (unlimited: boolean, n: number) =>
    unlimited ? t.common.unlimited : fill(t.mailboxes.sendAmount, { n })
  const storageQuotaLabel = (unlimited: boolean, bytes: number) =>
    unlimited
      ? t.common.unlimited
      : fill(t.mailboxes.storageAmount, { n: formatGiB(bytes) })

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
      if (!cancelled) setError(humanizeError(err, t.common.loadFailed))
    })
    return () => {
      cancelled = true
    }
  }, [token, load, t.common.loadFailed])

  useEffect(() => {
    if (!menuOpenId) return
    const close = () => setMenuOpenId(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuOpenId])

  useEffect(() => {
    if (searchParams.get('new') !== '1') return
    setNewUser('')
    setNewNick('')
    setModal('create')
    setError(null)
    searchParams.delete('new')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  function openNick(box: Inbox) {
    setActive(box)
    setNickValue(box.display_name || '')
    setModal('nickname')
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
    setReclaiming(false)
    setRetireToken(null)
    setRetireWarning(null)
    setRevealedKey(null)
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
      toast(t.mailboxes.nickUpdated)
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, t.common.saveFailed))
      setBusy(false)
    }
  }

  async function saveQuota() {
    if (!token || !active) return
    const send = Number(sendLimit)
    const gib = Number(storageGiB)
    const mailboxSendCap = 500
    const issue = quotaEditIssue({
      send,
      gib,
      currentSend: active.daily_send_limit,
      currentStorage: active.storage_quota_bytes,
      accountSend: me?.settings?.daily_send_limit,
      accountStorage: me?.settings?.storage_quota_bytes,
      mailboxSendCap,
    })
    if (issue === 'send-invalid') {
      setError(t.mailboxes.sendMustBeInt)
      return
    }
    if (issue === 'send-zero') {
      setError(t.mailboxes.sendMustBeAtLeastOne)
      return
    }
    if (issue === 'send-cap') {
      setError(fill(t.mailboxes.sendOverMailboxCap, { n: mailboxSendCap }))
      return
    }
    if (issue === 'storage-invalid') {
      setError(t.mailboxes.storageMustBeNonNeg)
      return
    }
    if (issue === 'storage-zero') {
      setError(t.mailboxes.storageMustBePositive)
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
      toast(t.mailboxes.quotaUpdated)
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, t.common.saveFailed))
      setBusy(false)
    }
  }

  async function createInbox() {
    if (!token) return
    const username = newUser.trim().toLowerCase()
    if (!username) {
      setError(t.mailboxes.usernameRequired)
      return
    }
    if (username.length < 7) {
      setError(t.mailboxes.usernameTooShort)
      return
    }
    if (username.length > 64) {
      setError(t.mailboxes.usernameTooLong)
      return
    }
    if (createBlockHint) {
      setError(createBlockHint)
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
      toast(res.message || t.mailboxes.createdNotice)
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, t.common.createFailed))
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

  function openReclaim(box: Inbox) {
    setActive(box)
    setModal('reclaim')
    setError(null)
    setMenuOpenId(null)
  }

  async function copyApiKey(box: Inbox) {
    if (!token) return
    setMenuOpenId(null)
    try {
      const res = await apiFetch<{ api_key: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(box.inbox_id)}/api-key`,
        token,
      )
      await navigator.clipboard.writeText(res.api_key)
      toast(t.inbox.keyCopied)
    } catch (err) {
      toast(humanizeError(err, t.inbox.copyKeyFailed), 'error')
    }
  }

  async function onReclaim() {
    if (!token || !active) return
    setReclaiming(true)
    setError(null)
    try {
      const res = await apiFetch<{ message?: string; api_key?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}/reclaim`,
        token,
        { method: 'POST' },
      )
      if (!res.api_key) {
        setError(t.inbox.reclaimFailed)
        return
      }
      setRevealedKey(res.api_key)
      try {
        await navigator.clipboard.writeText(res.api_key)
        toast(t.inbox.keyCopied)
      } catch {
        toast(t.inbox.copyKeyFailed, 'error')
      }
    } catch (err) {
      setError(humanizeError(err, t.inbox.reclaimFailed))
    } finally {
      setReclaiming(false)
    }
  }

  async function retireStep1() {
    if (!token || !active) return
    setBusy(true)
    setError(null)
    try {
      const step1 = await apiFetch<{ confirm_token: string; warning?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(active.inbox_id)}`,
        token,
        { method: 'DELETE' },
      )
      setRetireToken(step1.confirm_token)
      setRetireWarning(t.mailboxes.retireDefaultWarning)
      setBusy(false)
    } catch (err) {
      setError(humanizeError(err, t.mailboxes.retireFailed))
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
      toast(fill(t.mailboxes.retiredNotice, { email: active.email }))
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, t.mailboxes.retireFailed))
      setBusy(false)
    }
  }

  return (
    <div className="w-full space-y-5">
      <PageHeader
        title={t.mailboxes.title}
        description={
          me?.settings
            ? fill(t.mailboxes.planQuotaSummary, {
                plan: planName(me.plan, lang),
                send:
                  me.settings.daily_send_limit == null
                    ? t.common.emDash
                    : sendQuotaLabel(pool.sendUnlimited, pool.accountTotalSend),
                storage:
                  me.settings.storage_quota_bytes == null
                    ? t.common.emDash
                    : storageQuotaLabel(pool.storageUnlimited, pool.accountTotalStorage),
              })
            : undefined
        }
        actions={
          <Button variant="primary" onClick={openCreate}>
            <Plus className="h-4 w-4" />
            {t.mailboxes.newInbox}
          </Button>
        }
      />

      {error && !modal ? <InlineError message={error} onRetry={() => load().catch((err) => setError(humanizeError(err)))} /> : null}

      {!me && inboxes.length === 0 ? (
        <PageSkeleton rows={2} />
      ) : inboxes.length === 0 ? (
        <EmptyState
          icon={<Mail className="h-6 w-6" />}
          title={t.mailboxes.emptyTitle}
          description={t.mailboxes.emptyDesc}
          action={
            <Button variant="ink" size="sm" onClick={openCreate}>
              <Plus className="h-3.5 w-3.5" />
              {t.mailboxes.newInbox}
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {inboxes.map((box, i) => {
            const connected = Boolean(box.metadata?.agent_connected)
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
                      <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-paper-200 text-text-2">
                        <Mail className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0 space-y-1">
                            <p className="break-all text-[16px] font-semibold leading-snug text-[#1f1f1f]">
                              {box.email}
                            </p>
                            <button
                              type="button"
                              onClick={() => openNick(box)}
                              className="flex max-w-full items-center gap-1 text-left text-[14px] text-[#6b7280] hover:text-accent"
                            >
                              <span className="truncate">
                                {box.display_name || t.mailboxes.noNickname}
                              </span>
                              <Pencil className="h-3 w-3 shrink-0 opacity-50" />
                            </button>
                          </div>
                          <div className="relative flex shrink-0 items-center gap-2">
                            <Button
                              variant={connected ? 'outline' : 'ink'}
                              size="sm"
                              onClick={() => openConnect(box)}
                            >
                              {connected ? t.inbox.viewConnect : t.inbox.connectAgent}
                            </Button>
                            <button
                              type="button"
                              className="rounded-lg p-2 text-text-3 hover:bg-[#f0f1f3] hover:text-[#1f1f1f]"
                              aria-label={t.common.more}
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
                                className="absolute right-0 top-full z-10 mt-1 min-w-[160px] rounded-xl border border-[#e8eaed] bg-white py-1 shadow-lg"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <button
                                  type="button"
                                  className="block w-full px-3 py-2 text-left text-sm text-[#1f1f1f] hover:bg-[#f7f8fa]"
                                  onClick={() => void copyApiKey(box)}
                                >
                                  {t.inbox.copyKey}
                                </button>
                                <button
                                  type="button"
                                  className="block w-full px-3 py-2 text-left text-sm text-[#1f1f1f] hover:bg-[#f7f8fa]"
                                  onClick={() => openReclaim(box)}
                                >
                                  {t.inbox.reclaim}
                                </button>
                                <button
                                  type="button"
                                  className="block w-full px-3 py-2 text-left text-sm text-[var(--color-destructive)] hover:bg-[#fef2f2]"
                                  onClick={() => openRetire(box)}
                                >
                                  {t.mailboxes.retireAddress}
                                </button>
                              </div>
                            ) : null}
                          </div>
                        </div>

                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openQuota(box)}
                            className="rounded-full bg-[#f0f1f3] px-2.5 py-1 text-[14px] text-[#5c6675] hover:bg-[#e4e7ec]"
                            title={t.mailboxes.adjustQuota}
                          >
                            {fill(t.mailboxes.quotaChip, {
                              send: sendQuotaLabel(
                                isUnlimited(box.daily_send_limit),
                                Number(box.daily_send_limit ?? 50),
                              ),
                              storage: storageQuotaLabel(
                                isUnlimited(box.storage_quota_bytes),
                                Number(box.storage_quota_bytes || 0),
                              ),
                            })}
                          </button>
                          <span
                            className="text-[13px] text-text-4"
                            title={formatZonedTitle(box.created_at, lang)}
                          >
                            {fill(t.mailboxes.createdAt, {
                              date: formatDate(box.created_at, lang),
                            })}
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
          title={t.mailboxes.nickModalTitle}
          desc={t.mailboxes.nickModalDesc}
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <Label htmlFor="nick">{t.mailboxes.nickLabel}</Label>
          <Input
            id="nick"
            className="mt-1.5"
            value={nickValue}
            maxLength={64}
            onChange={(e) => setNickValue(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button variant="ink" onClick={saveNick} disabled={busy}>
              {busy ? t.common.saving : t.common.save}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'quota' && active ? (
        <ModalShell
          title={t.mailboxes.quotaModalTitle}
          desc={t.mailboxes.quotaModalDesc}
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          {me?.settings ? (
            <ul className="mb-4 space-y-1 rounded-xl bg-[#f7f8fa] px-3.5 py-3 text-[13px] leading-relaxed text-[#5c6675]">
              <li>
                {fill(t.mailboxes.quotaAccountTotal, {
                  send: sendQuotaLabel(pool.sendUnlimited, pool.accountTotalSend),
                  storage: storageQuotaLabel(pool.storageUnlimited, pool.accountTotalStorage),
                })}
              </li>
              <li>
                {fill(t.mailboxes.quotaAllocated, {
                  send: sendQuotaLabel(false, pool.allocatedSend),
                  storage: storageQuotaLabel(false, pool.allocatedStorage),
                })}
              </li>
              <li className="font-medium text-[#1f1f1f]">
                {fill(t.mailboxes.quotaAvailable, {
                  send: sendQuotaLabel(pool.sendUnlimited, pool.availableSend),
                  storage: storageQuotaLabel(pool.storageUnlimited, pool.availableStorage),
                })}
              </li>
            </ul>
          ) : null}
          <div className="space-y-3">
            <div>
              <Label htmlFor="send-limit">{t.mailboxes.dailySendLabel}</Label>
              <Input
                id="send-limit"
                type="number"
                min={
                  canKeepZero(active.daily_send_limit, me?.settings?.daily_send_limit)
                    ? 0
                    : 1
                }
                max={500}
                step={1}
                className="mt-1.5"
                value={sendLimit}
                onChange={(e) => setSendLimit(e.target.value)}
              />
              <p className="mt-1 text-[12px] text-text-4">
                {fill(t.mailboxes.dailySendCapHint, { n: 500 })}
              </p>
            </div>
            <div>
              <Label htmlFor="storage-gib">{t.mailboxes.storageLabel}</Label>
              <Input
                id="storage-gib"
                type="number"
                min={
                  canKeepZero(
                    active.storage_quota_bytes,
                    me?.settings?.storage_quota_bytes,
                  )
                    ? 0
                    : 0.01
                }
                step={0.1}
                className="mt-1.5"
                value={storageGiB}
                onChange={(e) => setStorageGiB(e.target.value)}
              />
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button variant="ink" onClick={saveQuota} disabled={busy}>
              {busy ? t.common.saving : t.common.save}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'create' ? (
        <ModalShell
          title={t.mailboxes.createModalTitle}
          desc={fill(t.mailboxes.createModalDesc, { domain })}
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          {me?.settings ? (
            <ul className="mb-3 space-y-1 rounded-xl bg-[#f7f8fa] px-3.5 py-3 text-[13px] leading-relaxed text-[#5c6675]">
              <li
                className={
                  pool.atCap ? 'font-medium text-[var(--color-destructive)]' : undefined
                }
              >
                {fill(t.mailboxes.createInboxCount, {
                  used: me.inbox_count,
                  max: me.max_inboxes,
                })}
              </li>
              <li>
                {fill(t.mailboxes.quotaAccountTotal, {
                  send: sendQuotaLabel(pool.sendUnlimited, pool.accountTotalSend),
                  storage: storageQuotaLabel(pool.storageUnlimited, pool.accountTotalStorage),
                })}
              </li>
              <li>
                {fill(t.mailboxes.quotaAllocated, {
                  send: sendQuotaLabel(false, pool.allocatedSend),
                  storage: storageQuotaLabel(false, pool.allocatedStorage),
                })}
              </li>
              <li
                className={
                  !pool.atCap && (pool.sendShort || pool.storageShort)
                    ? 'font-medium text-[var(--color-destructive)]'
                    : 'font-medium text-[#1f1f1f]'
                }
              >
                {fill(t.mailboxes.quotaAvailable, {
                  send: sendQuotaLabel(pool.sendUnlimited, pool.availableSend),
                  storage: storageQuotaLabel(pool.storageUnlimited, pool.availableStorage),
                })}
              </li>
            </ul>
          ) : null}
          {createBlockHint ? (
            <p className="mb-3 text-[13px] leading-relaxed text-[var(--color-destructive)]">
              {createBlockHint}
            </p>
          ) : (
            <p className="mb-3 text-[13px] leading-relaxed text-[#5c6675]">
              {pool.sendUnlimited && pool.storageUnlimited
                ? t.mailboxes.createModalAllocUnlimited
                : fill(t.mailboxes.createModalAlloc, {
                    send: sendQuotaLabel(pool.sendUnlimited, pool.createAllocSend),
                    storage: storageQuotaLabel(pool.storageUnlimited, pool.createAllocStorage),
                  })}
            </p>
          )}
          <div className="space-y-3">
            <div>
              <Label htmlFor="user">{t.mailboxes.usernameLabel}</Label>
              <div className="mt-1.5 flex items-center gap-2">
                <Input
                  id="user"
                  value={newUser}
                  onChange={(e) => setNewUser(e.target.value)}
                  placeholder="agent-name"
                  className="font-mono"
                  minLength={7}
                  maxLength={64}
                  disabled={createBlocked}
                />
                <span className="shrink-0 text-sm text-[var(--color-muted-foreground)]">
                  @{domain}
                </span>
              </div>
              <p className="mt-1 text-[13px] text-text-4">{t.mailboxes.usernameHint}</p>
            </div>
            <div>
              <Label htmlFor="new-nick">{t.mailboxes.nickOptionalLabel}</Label>
              <Input
                id="new-nick"
                className="mt-1.5"
                value={newNick}
                onChange={(e) => setNewNick(e.target.value)}
                maxLength={64}
                disabled={createBlocked}
              />
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button
              variant="ink"
              onClick={createInbox}
              disabled={busy || createBlocked}
            >
              {busy ? t.common.creating : t.common.create}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'reclaim' && active && revealedKey ? (
        <ModalShell
          title={t.inbox.apiKeyLabel}
          desc={t.inbox.reclaimNotice}
          onClose={closeModal}
        >
          <p className="break-all rounded-xl border border-[#e8eaed] bg-[#f7f8fa] p-3 font-mono text-[13px] leading-5 text-[#1f1f1f] select-all">
            {revealedKey}
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => {
                void (async () => {
                  try {
                    await navigator.clipboard.writeText(revealedKey)
                    toast(t.inbox.keyCopied)
                  } catch {
                    toast(t.inbox.copyKeyFailed, 'error')
                  }
                })()
              }}
            >
              {t.inbox.copyKey}
            </Button>
            <Button variant="ink" onClick={closeModal}>
              {t.common.done}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'reclaim' && active && !revealedKey ? (
        <ConfirmDialog
          open
          destructive
          busy={reclaiming}
          title={t.inbox.reclaimTitle}
          error={error}
          description={t.inbox.reclaimDesc}
          confirmLabel={t.inbox.reclaimConfirm}
          onClose={closeModal}
          onConfirm={() => {
            void onReclaim()
          }}
        />
      ) : null}

      {modal === 'retire' && active ? (
        <ConfirmDialog
          open
          destructive
          busy={busy}
          title={retireToken ? t.mailboxes.retireConfirmTitle : t.mailboxes.retireTitle}
          error={error}
          description={
            retireToken
              ? fill(t.mailboxes.retireConfirmDesc, {
                  warning: retireWarning || t.mailboxes.retireDefaultWarning,
                  email: active.email,
                })
              : fill(t.mailboxes.retireDesc, { email: active.email })
          }
          confirmLabel={retireToken ? t.mailboxes.retireConfirmLabel : t.common.continue}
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
        lang={lang}
        ownerEmail={me?.email || ownerEmail}
        inboxEmail={active?.email}
        inboxId={active?.inbox_id}
      />
    </div>
  )
}
