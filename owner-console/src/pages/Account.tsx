import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { motion } from 'motion/react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/PageHeader'

const AvatarCropDialog = lazy(() =>
  import('@/components/AvatarCropDialog').then((m) => ({ default: m.AvatarCropDialog })),
)
import { InlineError, PageSkeleton } from '@/components/EmptyState'
import { toast } from '@/components/Toast'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { fill, useConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { apiFetch, apiFetchBlob } from '@/lib/api'
import {
  AVATAR_ACCEPT,
  assertAvatarSourceFile,
  notifyOwnerProfileChanged,
} from '@/lib/avatar'
import { humanizeError } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

type Me = {
  email: string
  plan: string
  nickname?: string | null
  phone?: string | null
  address?: string | null
  company?: string | null
  has_avatar?: boolean
  avatar_url?: string | null
  organization_id: string
  inbox_count: number
  max_inboxes: number
  mail_domain: string
  base_url: string
  settings: {
    message_retention_days: number
    storage_quota_bytes: number
    attachment_max_bytes: number
    daily_send_limit: number
    daily_new_recipients_limit: number
    max_inboxes: number
  }
}

function gib(n: number) {
  return `${(n / (1024 * 1024 * 1024)).toFixed(1)} GiB`
}

function planDisplay(plan: string, lang: 'en' | 'zh') {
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

export function AccountPage() {
  const token = useAuthStore((s) => s.token)
  const t = useConsoleCopy()
  const { lang } = useLang()
  const [data, setData] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [avatarBusy, setAvatarBusy] = useState(false)
  const [avatarSrc, setAvatarSrc] = useState<string | null>(null)
  const [removeAvatarOpen, setRemoveAvatarOpen] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [cropFile, setCropFile] = useState<File | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const [nickname, setNickname] = useState('')
  const [phone, setPhone] = useState('')
  const [address, setAddress] = useState('')
  const [company, setCompany] = useState('')

  const loadAvatar = useCallback(
    async (hasAvatar: boolean) => {
      if (!token || !hasAvatar) {
        setAvatarSrc((prev) => {
          if (prev) URL.revokeObjectURL(prev)
          return null
        })
        return
      }
      try {
        const blob = await apiFetchBlob(
          '/v0/extensions/llmworld/owner/me/avatar',
          token,
        )
        const url = URL.createObjectURL(blob)
        setAvatarSrc((prev) => {
          if (prev) URL.revokeObjectURL(prev)
          return url
        })
      } catch {
        setAvatarSrc(null)
      }
    },
    [token],
  )

  const load = useCallback(async () => {
    if (!token) return
    const me = await apiFetch<Me>('/v0/extensions/llmworld/owner/me', token)
    setData(me)
    setNickname(me.nickname || me.email || '')
    setPhone(me.phone || '')
    setAddress(me.address || '')
    setCompany(me.company || '')
    await loadAvatar(Boolean(me.has_avatar))
  }, [token, loadAvatar])

  useEffect(() => {
    if (!token) return
    load().catch((err) => setError(humanizeError(err, t.common.loadFailed)))
    return () => {
      setAvatarSrc((prev) => {
        if (prev) URL.revokeObjectURL(prev)
        return null
      })
    }
  }, [token, load, t.common.loadFailed])

  if (error && !data) {
    return (
      <InlineError
        message={error}
        onRetry={() => {
          setError(null)
          load().catch((err) => setError(humanizeError(err, t.common.loadFailed)))
        }}
      />
    )
  }
  if (!data) {
    return <PageSkeleton rows={2} />
  }

  const s = data.settings
  const plan = (data.plan || 'default').toLowerCase()
  const displayNick = nickname.trim() || data.email

  async function saveProfile() {
    if (!token || !data) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch('/v0/extensions/llmworld/owner/me', token, {
        method: 'PATCH',
        body: JSON.stringify({
          nickname: nickname.trim() || data.email,
          phone,
          address,
          company,
        }),
      })
      toast(t.account.profileSaved)
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      const msg = payload?.message || (err instanceof Error ? err.message : t.common.saveFailed)
      setError(msg)
      toast(msg, 'error')
    } finally {
      setBusy(false)
    }
  }

  function onAvatarPicked(file: File | null) {
    if (!file) return
    setError(null)
    try {
      assertAvatarSourceFile(file)
      setCropFile(file)
    } catch (err) {
      const msg = err instanceof Error ? err.message : t.account.pickValidImage
      setError(msg)
      toast(msg, 'error')
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  async function uploadCroppedAvatar(prepared: File) {
    if (!token) return
    setAvatarBusy(true)
    setError(null)
    try {
      const form = new FormData()
      form.append('file', prepared)
      await apiFetch('/v0/extensions/llmworld/owner/me/avatar', token, {
        method: 'POST',
        body: form,
      })
      setCropFile(null)
      toast(t.account.avatarUpdated)
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      const msg = payload?.message || (err instanceof Error ? err.message : t.account.uploadFailed)
      setError(msg)
      toast(msg, 'error')
    } finally {
      setAvatarBusy(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  async function removeAvatar() {
    if (!token || !data?.has_avatar) return
    setAvatarBusy(true)
    setError(null)
    try {
      await apiFetch('/v0/extensions/llmworld/owner/me/avatar', token, {
        method: 'DELETE',
      })
      toast(t.account.avatarRemoved)
      setRemoveAvatarOpen(false)
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      const msg = humanizeError(err, t.account.removeFailed)
      setError(msg)
      toast(msg, 'error')
    } finally {
      setAvatarBusy(false)
    }
  }

  const limits = [
    {
      label: t.account.limitInboxes,
      hint: t.account.limitInboxesHint,
      value: `${data.inbox_count} / ${s.max_inboxes}`,
    },
    {
      label: t.account.limitDailySend,
      hint: t.account.limitDailySendHint,
      value: String(s.daily_send_limit),
    },
    {
      label: t.account.limitStorage,
      hint: t.account.limitStorageHint,
      value: gib(s.storage_quota_bytes),
    },
    {
      label: t.account.limitAttachment,
      hint: t.account.limitAttachmentHint,
      value: `${Math.round(s.attachment_max_bytes / (1024 * 1024))} MB`,
    },
    {
      label: t.account.limitRetention,
      hint: t.account.limitRetentionHint,
      value: fill(t.account.days, { n: s.message_retention_days }),
    },
  ]

  const inboxPct =
    s.max_inboxes > 0
      ? Math.min(100, Math.round((data.inbox_count / s.max_inboxes) * 100))
      : 0
  const inboxFull = s.max_inboxes > 0 && data.inbox_count >= s.max_inboxes

  return (
    <div className="w-full space-y-5">
      <PageHeader title={t.account.title} description={t.account.subtitle} />

      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="grid items-stretch gap-4 lg:grid-cols-12"
      >
        <section className="flex h-full flex-col rounded-lg border border-line bg-white p-5 md:p-6 lg:col-span-8">
          <input
            ref={fileRef}
            type="file"
            accept={AVATAR_ACCEPT}
            className="hidden"
            onChange={(e) => onAvatarPicked(e.target.files?.[0] || null)}
          />

          <div className="flex items-start gap-4">
            <button
              type="button"
              disabled={avatarBusy}
              onClick={() => fileRef.current?.click()}
              className="group relative h-[4.5rem] w-[4.5rem] shrink-0 overflow-hidden rounded-full ring-1 ring-line-strong transition hover:ring-action"
              title={t.account.avatarClickTitle}
            >
              {avatarSrc ? (
                <img src={avatarSrc} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full w-full items-center justify-center bg-[#1f2937] text-2xl font-semibold text-white">
                  {(displayNick || 'U').slice(0, 1).toUpperCase()}
                </div>
              )}
              <span className="absolute inset-x-0 bottom-0 bg-black/55 py-0.5 text-center text-[12px] text-white opacity-0 transition group-hover:opacity-100">
                {avatarBusy ? '…' : t.account.replace}
              </span>
            </button>
            <div className="min-w-0 flex-1 pt-0.5">
              <h2 className="text-[16px] font-semibold text-[#1f1f1f]">{t.account.profile}</h2>
              <p className="mt-0.5 truncate text-[14px] text-text-3">{data.email}</p>
              <div className="mt-2 flex flex-wrap gap-3 text-[14px]">
                <button
                  type="button"
                  disabled={avatarBusy}
                  onClick={() => fileRef.current?.click()}
                  className="text-accent underline-offset-2 hover:underline"
                >
                  {data.has_avatar ? t.account.changeAvatar : t.account.uploadAvatar}
                </button>
                {data.has_avatar ? (
                  <button
                    type="button"
                    disabled={avatarBusy}
                    onClick={() => setRemoveAvatarOpen(true)}
                    className="text-text-3 hover:text-danger"
                  >
                    {t.account.remove}
                  </button>
                ) : null}
              </div>
            </div>
          </div>

          <div className="mt-5 space-y-3.5">
            <div>
              <Label htmlFor="nickname" className="text-[14px] text-[#6b7280]">
                {t.account.nickname}
              </Label>
              <Input
                id="nickname"
                className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                value={nickname}
                maxLength={64}
                placeholder={data.email}
                onChange={(e) => setNickname(e.target.value)}
              />
              <p className="mt-1 text-[13px] text-text-4">{t.account.nicknameHint}</p>
            </div>
            <button
              type="button"
              className="flex w-full items-center justify-between rounded-md px-1 py-1 text-left text-[13px] font-medium text-text-2 hover:text-text-1"
              aria-expanded={showAdvanced}
              onClick={() => setShowAdvanced((v) => !v)}
            >
              <span>{showAdvanced ? t.account.hideAdvanced : t.account.showAdvanced}</span>
              <ChevronDown
                className={cn('h-4 w-4 text-text-3 transition-transform', showAdvanced && 'rotate-180')}
              />
            </button>
            {showAdvanced ? (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <Label htmlFor="phone" className="text-[14px] text-[#6b7280]">
                      {t.account.phone}
                    </Label>
                    <Input
                      id="phone"
                      className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                      value={phone}
                      maxLength={32}
                      placeholder={t.account.notFilled}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="company" className="text-[14px] text-[#6b7280]">
                      {t.account.company}
                    </Label>
                    <Input
                      id="company"
                      className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                      value={company}
                      maxLength={120}
                      placeholder={t.account.notFilled}
                      onChange={(e) => setCompany(e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <Label htmlFor="address" className="text-[14px] text-[#6b7280]">
                    {t.account.address}
                  </Label>
                  <Input
                    id="address"
                    className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                    value={address}
                    maxLength={200}
                    placeholder={t.account.notFilled}
                    onChange={(e) => setAddress(e.target.value)}
                  />
                </div>
                <p className="truncate font-mono text-[12px] text-text-4">
                  {fill(t.account.orgId, { id: data.organization_id })}
                </p>
              </>
            ) : null}
          </div>

          <div className="mt-auto flex items-center justify-end gap-3 border-t border-line pt-4">
            <Button variant="primary" size="sm" onClick={saveProfile} disabled={busy}>
              {busy ? t.common.saving : t.account.saveProfile}
            </Button>
          </div>
        </section>

        <section className="flex h-full flex-col rounded-lg border border-line bg-white p-5 md:p-6 lg:col-span-4">
          <div>
            <h2 className="text-base font-semibold text-text-1">{t.account.planLimits}</h2>
            <p className="mt-0.5 text-sm text-text-3">{planDisplay(plan, lang)}</p>
          </div>

          <div
            className={cn(
              'mt-4 rounded-xl px-4 py-3',
              inboxFull ? 'bg-warning-bg' : 'bg-paper-100',
            )}
          >
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px]">
              <span className={inboxFull ? 'font-medium text-warning' : 'text-text-3'}>
                {t.account.inboxUsage}
              </span>
              <span className="flex items-baseline gap-2 tabular-nums">
                <span className={inboxFull ? 'font-medium text-warning' : 'text-text-1'}>
                  {data.inbox_count}/{s.max_inboxes}
                </span>
                <span
                  className={cn(
                    'font-medium',
                    inboxFull ? 'text-warning' : 'text-text-2',
                  )}
                >
                  {inboxPct}%
                </span>
              </span>
            </div>
            <div
              className="h-2 w-full overflow-hidden rounded-full bg-line"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={inboxPct}
              aria-valuetext={`${data.inbox_count}/${s.max_inboxes}, ${inboxPct}%`}
              aria-label={t.account.inboxUsage}
            >
              <div
                className={cn(
                  'h-full rounded-full',
                  inboxFull ? 'bg-warning' : 'bg-action',
                )}
                style={{ width: `${inboxPct}%` }}
              />
            </div>
            {inboxFull ? (
              <p className="mt-2 text-[13px] leading-snug text-warning">
                {t.account.inboxQuotaFull}
              </p>
            ) : null}
            <p className="mt-2 text-[13px] text-text-4">@{data.mail_domain}</p>
          </div>

          <ul className="mt-5 divide-y divide-line rounded-xl border border-line">
            {limits.map((item) => (
              <li
                key={item.label}
                className="flex items-baseline justify-between gap-3 px-4 py-2.5"
              >
                <div className="min-w-0">
                  <span className="text-sm text-text-1">{item.label}</span>
                  <span className="ml-2 text-[13px] text-text-4">{item.hint}</span>
                </div>
                <span className="shrink-0 text-base font-semibold tabular-nums text-text-1">
                  {item.value}
                </span>
              </li>
            ))}
          </ul>

          <p className="mt-auto pt-4 text-[13px] leading-relaxed text-text-3">
            {t.account.planFootnote}
          </p>
        </section>
      </motion.div>

      {cropFile ? (
        <Suspense fallback={null}>
          <AvatarCropDialog
            open
            file={cropFile}
            busy={avatarBusy}
            onClose={() => {
              setCropFile(null)
              if (fileRef.current) fileRef.current.value = ''
            }}
            onConfirm={uploadCroppedAvatar}
          />
        </Suspense>
      ) : null}

      <ConfirmDialog
        open={removeAvatarOpen}
        destructive
        busy={avatarBusy}
        title={t.account.removeAvatarTitle}
        description={t.account.removeAvatarDesc}
        confirmLabel={t.account.remove}
        onClose={() => setRemoveAvatarOpen(false)}
        onConfirm={() => void removeAvatar()}
      />
    </div>
  )
}
