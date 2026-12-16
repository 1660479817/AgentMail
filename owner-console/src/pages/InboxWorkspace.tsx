import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { MoreHorizontal, Pencil, Plus } from 'lucide-react'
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
import { maskApiKey } from '@/lib/apiKeyDisplay'
import { humanizeError } from '@/lib/errors'
import { accountQuota, canKeepZero, isUnlimited, quotaEditIssue } from '@/lib/quota'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import { ContactsPage } from '@/pages/Contacts'

type InboxDetail = {
  inbox_id: string
  email: string
  display_name?: string | null
  status: string
  created_at: string
  bio?: string
  daily_send_limit?: number | null
  storage_quota_bytes?: number | null
  metadata?: { bio?: string; intro?: string; agent_connected?: boolean }
  send_quota: {
    day: string
    limit: number
    sent: number
    remaining: number
  }
  storage?: { used_bytes: number; quota_bytes: number }
  api_key?: {
    api_key_id?: string | null
    prefix: string
    enabled: boolean
    configured?: boolean
    display?: string
  } | null
  imap?: { host: string; port: number; username: string }
  smtp?: { host: string; ports: number[]; username: string }
}

type InboxListItem = {
  inbox_id: string
  email: string
  display_name?: string | null
  daily_send_limit?: number | null
  storage_quota_bytes?: number | null
}

type Me = {
  email?: string | null
  plan: string
  settings: {
    message_retention_days: number
    max_inboxes: number
    daily_send_limit?: number
    storage_quota_bytes?: number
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

function formatBytes(n: number) {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

function clampRatio(used: number, limit: number) {
  if (limit <= 0) return 0
  return Math.min(1, Math.max(0, used / limit))
}

export function InboxWorkspacePage() {
  const { inboxId = '', tab: tabParam } = useParams<{ inboxId: string; tab?: string }>()
  const tab = tabParam === 'contacts' ? 'contacts' : 'overview'
  const token = useAuthStore((s) => s.token)
  const ownerEmail = useAuthStore((s) => s.email)
  const t = useConsoleCopy()
  const { lang } = useLang()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  const [inbox, setInbox] = useState<InboxDetail | null>(null)
  const [inboxes, setInboxes] = useState<InboxListItem[]>([])
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [reclaiming, setReclaiming] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  const [modal, setModal] = useState<ModalKind>(null)
  const [nickValue, setNickValue] = useState('')
  const [sendLimit, setSendLimit] = useState('50')
  const [storageGiB, setStorageGiB] = useState('1')
  const [newUser, setNewUser] = useState('')
  const [newNick, setNewNick] = useState('')
  const [retireToken, setRetireToken] = useState<string | null>(null)
  const [retireWarning, setRetireWarning] = useState<string | null>(null)
  const [revealedKey, setRevealedKey] = useState<string | null>(null)

  const domain = me?.mail_domain || 'llmworld.net'
  const baseUrl = me?.base_url || 'https://agentmail.llmworld.net'

  const loadList = useCallback(async () => {
    if (!token) return
    const [boxes, profile] = await Promise.all([
      apiFetch<{ inboxes: InboxListItem[] }>('/v0/extensions/llmworld/owner/inboxes', token),
      apiFetch<Me>('/v0/extensions/llmworld/owner/me', token),
    ])
    setInboxes(boxes.inboxes || [])
    setMe(profile)
    window.dispatchEvent(new Event('owner-inboxes-changed'))
  }, [token])

  const loadInbox = useCallback(async () => {
    if (!token || !inboxId) return
    const d = await apiFetch<InboxDetail>(
      `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inboxId)}`,
      token,
    )
    setInbox(d)
  }, [token, inboxId])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    loadList().catch((err) => {
      if (!cancelled) setError(humanizeError(err, t.common.loadFailed))
    })
    return () => {
      cancelled = true
    }
  }, [token, loadList, t.common.loadFailed])

  useEffect(() => {
    if (!token || !inboxId) return
    let cancelled = false
    setError(null)
    loadInbox().catch((err) => {
      if (!cancelled) setError(humanizeError(err, t.common.loadFailed))
    })
    return () => {
      cancelled = true
    }
  }, [token, inboxId, loadInbox, t.common.loadFailed])

  useEffect(() => {
    if (searchParams.get('new') !== '1') return
    setNewUser('')
    setNewNick('')
    setModal('create')
    setError(null)
    searchParams.delete('new')
    setSearchParams(searchParams, { replace: true })
  }, [searchParams, setSearchParams])

  useEffect(() => {
    if (!menuOpen) return
    const close = () => setMenuOpen(false)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuOpen])

  const pool = accountQuota({
    accountSend: me?.settings?.daily_send_limit,
    accountStorage: me?.settings?.storage_quota_bytes,
    inboxes,
    maxInboxes: me?.max_inboxes,
    inboxCount: me?.inbox_count,
  })
  const atCap = pool.atCap
  const createBlockHint = (() => {
    if (atCap) return t.mailboxes.createBlockedInboxCap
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

  function closeModal() {
    setModal(null)
    setBusy(false)
    setReclaiming(false)
    setRetireToken(null)
    setRetireWarning(null)
    setRevealedKey(null)
  }

  async function saveNick() {
    if (!token || !inbox) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}`,
        token,
        { method: 'PATCH', body: JSON.stringify({ display_name: nickValue }) },
      )
      toast(t.mailboxes.nickUpdated)
      closeModal()
      await Promise.all([loadInbox(), loadList()])
    } catch (err) {
      setError(humanizeError(err, t.common.saveFailed))
      setBusy(false)
    }
  }

  async function saveQuota() {
    if (!token || !inbox) return
    const send = Number(sendLimit)
    const gib = Number(storageGiB)
    const mailboxSendCap = 500
    const issue = quotaEditIssue({
      send,
      gib,
      currentSend: inbox.daily_send_limit,
      currentStorage: inbox.storage_quota_bytes,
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
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}`,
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
      await Promise.all([loadInbox(), loadList()])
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
      const res = await apiFetch<{ message?: string; inbox_id?: string }>(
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
      await loadList()
      const createdId = res.inbox_id
      if (createdId) {
        navigate(`/inboxes/${encodeURIComponent(createdId)}`)
      } else {
        const boxes = await apiFetch<{ inboxes: InboxListItem[] }>(
          '/v0/extensions/llmworld/owner/inboxes',
          token,
        )
        const match = (boxes.inboxes || []).find(
          (b) => b.email.toLowerCase() === `${username}@${domain}`.toLowerCase(),
        )
        if (match) navigate(`/inboxes/${encodeURIComponent(match.inbox_id)}`)
      }
    } catch (err) {
      setError(humanizeError(err, t.common.createFailed))
      setBusy(false)
    }
  }

  async function copyApiKey() {
    if (!token || !inbox) return
    setMenuOpen(false)
    try {
      const res = await apiFetch<{ api_key: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}/api-key`,
        token,
      )
      await navigator.clipboard.writeText(res.api_key)
      toast(t.inbox.keyCopied)
    } catch (err) {
      toast(humanizeError(err, t.inbox.copyKeyFailed), 'error')
    }
  }

  async function onReclaim() {
    if (!token || !inbox) return
    setReclaiming(true)
    setError(null)
    try {
      const res = await apiFetch<{ message?: string; api_key?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}/reclaim`,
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
      void loadInbox().catch(() => {})
    } catch (err) {
      setError(humanizeError(err, t.inbox.reclaimFailed))
    } finally {
      setReclaiming(false)
    }
  }

  async function retireStep1() {
    if (!token || !inbox) return
    setBusy(true)
    setError(null)
    try {
      const step1 = await apiFetch<{ confirm_token: string; warning?: string }>(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}`,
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
    if (!token || !inbox || !retireToken) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inbox.inbox_id)}?confirm_token=${encodeURIComponent(retireToken)}`,
        token,
        { method: 'DELETE' },
      )
      toast(fill(t.mailboxes.retiredNotice, { email: inbox.email }))
      closeModal()
      const boxes = await apiFetch<{ inboxes: InboxListItem[] }>(
        '/v0/extensions/llmworld/owner/inboxes',
        token,
      )
      window.dispatchEvent(new Event('owner-inboxes-changed'))
      const next = (boxes.inboxes || [])[0]
      if (next) navigate(`/inboxes/${encodeURIComponent(next.inbox_id)}`, { replace: true })
      else navigate('/home', { replace: true })
    } catch (err) {
      setError(humanizeError(err, t.mailboxes.retireFailed))
      setBusy(false)
    }
  }

  const createModal =
    modal === 'create' ? (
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
            <li className={atCap ? 'font-medium text-[var(--color-destructive)]' : undefined}>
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
                !atCap && (pool.sendShort || pool.storageShort)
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
          <Button variant="ink" onClick={createInbox} disabled={busy || createBlocked}>
            {busy ? t.common.creating : t.common.create}
          </Button>
        </div>
      </ModalShell>
    ) : null

  // Empty account — no inbox id in URL or list empty
  if (!inboxId) {
    if (me && inboxes.length === 0) {
      return (
        <div className="w-full space-y-5">
          <EmptyState
            title={t.mailboxes.emptyTitle}
            description={t.mailboxes.emptyDesc}
            action={
              <Button variant="ink" size="sm" onClick={() => setModal('create')}>
                <Plus className="h-3.5 w-3.5" />
                {t.mailboxes.newInbox}
              </Button>
            }
          />
          {createModal}
        </div>
      )
    }
    if (inboxes.length > 0) {
      return <Navigate to={`/inboxes/${encodeURIComponent(inboxes[0].inbox_id)}`} replace />
    }
    return <PageSkeleton rows={2} />
  }

  if (error && !inbox) {
    return (
      <InlineError
        message={error}
        onRetry={() => {
          setError(null)
          loadInbox().catch((err) => setError(humanizeError(err, t.common.loadFailed)))
        }}
      />
    )
  }

  if (!inbox) return <PageSkeleton rows={2} />

  const q = inbox.send_quota
  const storage = inbox.storage
  const sendCapUnlimited = isUnlimited(q.limit)
  const storageCapUnlimited = isUnlimited(storage?.quota_bytes)
  const sendRatio = clampRatio(q.sent, q.limit)
  const storageUsed = storage?.used_bytes || 0
  const storageQuota = storageCapUnlimited ? 0 : Number(storage?.quota_bytes || 0)
  const storageRatio = clampRatio(storageUsed, storageQuota)
  const hasKey = Boolean(inbox.api_key?.prefix || inbox.api_key?.configured)
  const keyLabel = hasKey
    ? inbox.api_key!.display || maskApiKey(inbox.api_key!.prefix)
    : t.inbox.issueKey
  const retentionDays = me?.settings?.message_retention_days

  return (
    <div className="flex w-full flex-col gap-6">
      {error && !modal ? <InlineError message={error} /> : null}

      <PageHeader
        title={<span className="break-all">{inbox.email}</span>}
        description={
          <button
            type="button"
            onClick={() => {
              setNickValue(inbox.display_name || '')
              setModal('nickname')
              setError(null)
            }}
            className="inline-flex max-w-full items-center gap-1.5 text-left hover:text-accent"
          >
            <span
              className={cn(
                'min-w-0 truncate',
                inbox.display_name ? 'text-text-2' : 'text-text-3',
              )}
            >
              {inbox.display_name || t.mailboxes.setIdentity}
            </span>
            <Pencil className="h-3 w-3 shrink-0 opacity-50" />
          </button>
        }
        actions={
          <div className="relative flex items-center gap-2">
            <Button
              variant={hasKey ? 'secondary' : 'primary'}
              size="sm"
              onClick={() => {
                setModal('connect')
                setError(null)
              }}
            >
              {hasKey ? t.inbox.setupGuide : t.inbox.connectAgent}
            </Button>
            <button
              type="button"
              className="rounded-md p-2 text-text-3 hover:bg-paper-100 hover:text-text-1"
              aria-label={t.common.more}
              onClick={(e) => {
                e.stopPropagation()
                setMenuOpen((v) => !v)
              }}
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>
            {menuOpen ? (
              <div
                className="absolute right-0 top-full z-10 mt-1 min-w-[160px] rounded-xl border border-line bg-white py-1 shadow-[var(--shadow-2)]"
                onClick={(e) => e.stopPropagation()}
              >
                <button
                  type="button"
                  className="block w-full px-3 py-2 text-left text-sm text-danger hover:bg-danger-bg"
                  onClick={() => {
                    setMenuOpen(false)
                    setRetireToken(null)
                    setRetireWarning(null)
                    setModal('retire')
                    setError(null)
                  }}
                >
                  {t.mailboxes.retireAddress}
                </button>
              </div>
            ) : null}
          </div>
        }
      />

      <div role="tablist" className="flex gap-1 border-b border-line">
        <Link
          role="tab"
          aria-selected={tab === 'overview'}
          to={`/inboxes/${encodeURIComponent(inbox.inbox_id)}`}
          className={cn(
            '-mb-px border-b-2 px-3 py-2 text-sm font-medium transition-colors',
            tab === 'overview'
              ? 'border-action text-text-1'
              : 'border-transparent text-text-3 hover:text-text-1',
          )}
        >
          {t.shell.tabOverview}
        </Link>
        <Link
          role="tab"
          aria-selected={tab === 'contacts'}
          to={`/inboxes/${encodeURIComponent(inbox.inbox_id)}/contacts`}
          className={cn(
            '-mb-px border-b-2 px-3 py-2 text-sm font-medium transition-colors',
            tab === 'contacts'
              ? 'border-action text-text-1'
              : 'border-transparent text-text-3 hover:text-text-1',
          )}
        >
          {t.shell.tabContacts}
        </Link>
      </div>

      {tab === 'contacts' ? (
        <ContactsPage inboxId={inbox.inbox_id} embedded />
      ) : (
        <div className="space-y-4">
          <Card className="border-line shadow-none">
            <CardContent className="space-y-4 p-5 md:p-6">
              <h2 className="text-base font-semibold leading-6 text-text-1">
                {t.inbox.apiKeyLabel}
              </h2>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="font-mono text-[13px] leading-5 text-text-1">{keyLabel}</span>
                <div className="flex flex-wrap items-center gap-2">
                  {hasKey ? (
                    <Button variant="secondary" size="sm" onClick={() => void copyApiKey()}>
                      {t.inbox.copyKey}
                    </Button>
                  ) : null}
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setModal('reclaim')
                      setError(null)
                    }}
                  >
                    {hasKey ? t.inbox.reclaim : t.inbox.issueKey}
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="border-line shadow-none">
            <CardContent className="space-y-5 p-5 md:p-6">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold leading-6 text-text-1">
                    {t.inbox.usageTitle}
                  </h2>
                  <p className="mt-0.5 text-[12px] leading-4 text-text-3">
                    {[
                      retentionDays != null
                        ? fill(t.inbox.retentionDays, { n: retentionDays })
                        : null,
                      me ? fill(t.inbox.planLabel, { plan: planName(me.plan, lang) }) : null,
                      fill(t.inbox.quotaDay, { day: q.day }),
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setSendLimit(String(inbox.daily_send_limit ?? q.limit ?? 50))
                    setStorageGiB(formatGiB(inbox.storage_quota_bytes ?? storageQuota))
                    setModal('quota')
                    setError(null)
                  }}
                >
                  {t.mailboxes.adjustQuota}
                </Button>
              </div>

              <div>
                <div className="mb-1.5 flex items-baseline justify-between gap-2">
                  <span className="text-sm leading-[22px] text-text-2">{t.inbox.todaySend}</span>
                  <span className="tabular-nums text-sm font-medium text-text-1">
                    {fill(t.inbox.sentTodayRatio, {
                      sent: q.sent,
                      limit: sendCapUnlimited ? t.common.unlimited : q.limit,
                    })}
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-paper-200">
                  <div
                    className="h-full rounded-full bg-action transition-[width] duration-150 ease-out"
                    style={{
                      width: sendCapUnlimited
                        ? '0%'
                        : `${Math.max(sendRatio * 100, q.sent > 0 ? 2 : 0)}%`,
                    }}
                  />
                </div>
                <p className="mt-1.5 text-[12px] leading-4 text-text-3">
                  {sendCapUnlimited
                    ? t.common.unlimited
                    : q.limit > 0 && q.sent >= q.limit
                      ? t.inbox.sendLimitReached
                      : fill(t.inbox.remainingSend, { n: Math.max(0, q.limit - q.sent) })}
                </p>
              </div>

              <div>
                <div className="mb-1.5 flex items-baseline justify-between gap-2">
                  <span className="text-sm leading-[22px] text-text-2">{t.inbox.usedStorage}</span>
                  <span className="tabular-nums text-sm font-medium text-text-1">
                    {fill(t.inbox.storageRatio, {
                      used: formatBytes(storageUsed),
                      quota: storageCapUnlimited
                        ? t.common.unlimited
                        : formatBytes(storageQuota),
                    })}
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-paper-200">
                  <div
                    className="h-full rounded-full bg-action transition-[width] duration-150 ease-out"
                    style={{
                      width: storageCapUnlimited
                        ? '0%'
                        : `${Math.max(storageRatio * 100, storageUsed > 0 ? 2 : 0)}%`,
                    }}
                  />
                </div>
                <p className="mt-1.5 text-[12px] leading-4 text-text-3">
                  {storageCapUnlimited
                    ? t.common.unlimited
                    : fill(t.inbox.storageRemaining, {
                        remaining: formatBytes(Math.max(0, storageQuota - storageUsed)),
                      })}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {modal === 'nickname' ? (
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
            <Button variant="ink" onClick={() => void saveNick()} disabled={busy}>
              {busy ? t.common.saving : t.common.save}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'quota' ? (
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
                  canKeepZero(inbox.daily_send_limit, me?.settings?.daily_send_limit) ? 0 : 1
                }
                max={500}
                step={1}
                className="mt-1.5"
                value={sendLimit}
                onChange={(e) => setSendLimit(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="storage-gib">{t.mailboxes.storageLabel}</Label>
              <Input
                id="storage-gib"
                type="number"
                min={
                  canKeepZero(inbox.storage_quota_bytes, me?.settings?.storage_quota_bytes)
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

      {createModal}

      {modal === 'reclaim' && revealedKey ? (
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

      {modal === 'reclaim' && !revealedKey ? (
        <ConfirmDialog
          open
          destructive
          busy={reclaiming}
          title={hasKey ? t.inbox.reclaimTitle : t.inbox.issueKeyTitle}
          error={error}
          description={t.inbox.reclaimDesc}
          confirmLabel={hasKey ? t.inbox.reclaimConfirm : t.inbox.issueConfirm}
          onClose={closeModal}
          onConfirm={() => {
            void onReclaim()
          }}
        />
      ) : null}

      {modal === 'retire' ? (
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
                  email: inbox.email,
                })
              : fill(t.mailboxes.retireDesc, { email: inbox.email })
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
        open={modal === 'connect'}
        onClose={closeModal}
        baseUrl={baseUrl}
        lang={lang}
        ownerEmail={me?.email || ownerEmail}
        inboxEmail={inbox.email}
        inboxId={inbox.inbox_id}
      />
    </div>
  )
}
