import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'motion/react'
import { AvatarCropDialog } from '@/components/AvatarCropDialog'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { InlineError, PageSkeleton } from '@/components/EmptyState'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch, apiFetchBlob } from '@/lib/api'
import {
  AVATAR_ACCEPT,
  assertAvatarSourceFile,
  notifyOwnerProfileChanged,
} from '@/lib/avatar'
import { humanizeError } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'

type NextUpgrade = {
  from: string
  to: string
  cost: number
} | null

type Me = {
  email: string
  plan: string
  nickname?: string | null
  phone?: string | null
  address?: string | null
  company?: string | null
  has_avatar?: boolean
  avatar_url?: string | null
  points?: number
  points_meta?: {
    points: number
    earned_today: boolean
    earn_rule?: string
    upgrade_costs?: { pro: number; business: number }
    next_upgrade: NextUpgrade
  }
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

function planLabel(p: string) {
  const map: Record<string, string> = {
    free: 'Free',
    pro: 'Pro',
    business: 'Business',
    custom: 'Custom',
  }
  return map[p] || p
}

function planTier(p: string) {
  const map: Record<string, string> = {
    free: '1',
    pro: '2',
    business: '3',
    custom: '定制',
  }
  return map[p] || '—'
}

export function AccountPage() {
  const token = useAuthStore((s) => s.token)
  const [data, setData] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [avatarBusy, setAvatarBusy] = useState(false)
  const [avatarSrc, setAvatarSrc] = useState<string | null>(null)
  const [cropFile, setCropFile] = useState<File | null>(null)
  const [upgradeOpen, setUpgradeOpen] = useState(false)
  const [removeAvatarOpen, setRemoveAvatarOpen] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)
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
    load().catch((err) => setError(humanizeError(err, '加载失败')))
    return () => {
      setAvatarSrc((prev) => {
        if (prev) URL.revokeObjectURL(prev)
        return null
      })
    }
  }, [token, load])

  if (error && !data) {
    return (
      <InlineError
        message={error}
        onRetry={() => {
          setError(null)
          load().catch((err) => setError(humanizeError(err, '加载失败')))
        }}
      />
    )
  }
  if (!data) {
    return <PageSkeleton rows={2} />
  }

  const s = data.settings
  const plan = (data.plan || 'free').toLowerCase()
  const points = data.points_meta?.points ?? data.points ?? 0
  const next = data.points_meta?.next_upgrade ?? null
  const earnedToday = Boolean(data.points_meta?.earned_today)
  const displayNick = nickname.trim() || data.email

  function requestUpgrade() {
    if (!next) {
      setNotice(
        plan === 'business' || plan === 'custom'
          ? '当前已是最高自助档或定制档。如需调整限额请联系运营。'
          : '当前档位无法自助升档，请联系运营。',
      )
      return
    }
    if (points < next.cost) {
      setNotice(
        `升至 ${planLabel(next.to)} 需要 ${next.cost} 积分，当前 ${points} 分。每天成功发信可积 1 分。`,
      )
      return
    }
    setUpgradeOpen(true)
  }

  async function onUpgrade() {
    if (!token || !next) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await apiFetch<{ message?: string; plan?: string; points?: number }>(
        '/v0/extensions/llmworld/owner/upgrade',
        token,
        { method: 'POST', body: JSON.stringify({ target_plan: next.to }) },
      )
      setNotice(res.message || `已升级到 ${planLabel(res.plan || next.to)}`)
      setUpgradeOpen(false)
      await load()
    } catch (err) {
      setError(humanizeError(err, '升级失败'))
    } finally {
      setBusy(false)
    }
  }

  async function saveProfile() {
    if (!token || !data) return
    setBusy(true)
    setError(null)
    setNotice(null)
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
      setNotice('资料已保存')
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '保存失败'))
    } finally {
      setBusy(false)
    }
  }

  function onAvatarPicked(file: File | null) {
    if (!file) return
    setError(null)
    setNotice(null)
    try {
      assertAvatarSourceFile(file)
      setCropFile(file)
    } catch (err) {
      setError(err instanceof Error ? err.message : '请选择有效图片')
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  async function uploadCroppedAvatar(prepared: File) {
    if (!token) return
    setAvatarBusy(true)
    setError(null)
    setNotice(null)
    try {
      const form = new FormData()
      form.append('file', prepared)
      await apiFetch('/v0/extensions/llmworld/owner/me/avatar', token, {
        method: 'POST',
        body: form,
      })
      setCropFile(null)
      setNotice('头像已更新')
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '上传失败'))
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
      setNotice('头像已移除')
      setRemoveAvatarOpen(false)
      await load()
      notifyOwnerProfileChanged()
    } catch (err) {
      setError(humanizeError(err, '移除失败'))
    } finally {
      setAvatarBusy(false)
    }
  }

  const limits = [
    {
      label: '邮箱数',
      hint: '账号合计',
      value: `${data.inbox_count} / ${s.max_inboxes}`,
    },
    {
      label: '日发送',
      hint: '主账号总额，可分配到各邮箱',
      value: String(s.daily_send_limit),
    },
    {
      label: '日新收件人',
      hint: '主账号统一计数',
      value: String(s.daily_new_recipients_limit),
    },
    {
      label: '存储',
      hint: '主账号总额，可分配到各邮箱',
      value: gib(s.storage_quota_bytes),
    },
    {
      label: '单附件',
      hint: '上限',
      value: `${Math.round(s.attachment_max_bytes / (1024 * 1024))} MB`,
    },
    {
      label: '邮件保留',
      hint: '到期删除',
      value: `${s.message_retention_days} 天`,
    },
  ]

  const atTopPlan = !next && (plan === 'business' || plan === 'custom')
  const upgradeLabel = next
    ? `升至 ${planLabel(next.to)}（${next.cost} 积分）`
    : atTopPlan
      ? '已是最高档'
      : '提升档位'

  const inboxPct =
    s.max_inboxes > 0
      ? Math.min(100, Math.round((data.inbox_count / s.max_inboxes) * 100))
      : 0

  return (
    <div className="w-full space-y-5">
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-wrap items-end justify-between gap-3"
      >
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-[#1f1f1f]">账号</h1>
          <p className="mt-1 text-sm text-[#8b919a]">左侧改资料，右侧看档位与积分</p>
        </div>
      </motion.div>

      {error ? (
        <p className="rounded-xl bg-[#fef2f2] px-4 py-3 text-sm text-[var(--color-destructive)]">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-xl bg-[#eef4ff] px-4 py-3 text-sm text-[var(--color-primary)]">
          {notice}
        </p>
      ) : null}

      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.04 }}
        className="grid items-start gap-4 lg:grid-cols-2"
      >
        {/* Left: profile — fills its column, no empty white */}
        <section className="rounded-2xl border border-[#e8eaed] bg-white p-5 md:p-6">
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
              className="group relative h-[4.5rem] w-[4.5rem] shrink-0 overflow-hidden rounded-full ring-1 ring-[#d9dee7] transition hover:ring-[var(--color-primary)]"
              title="点击更换头像（居中裁成正方形，与侧栏圆形一致）"
            >
              {avatarSrc ? (
                <img src={avatarSrc} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full w-full items-center justify-center bg-[#1f2937] text-2xl font-semibold text-white">
                  {(displayNick || 'U').slice(0, 1).toUpperCase()}
                </div>
              )}
              <span className="absolute inset-x-0 bottom-0 bg-black/55 py-0.5 text-center text-[12px] text-white opacity-0 transition group-hover:opacity-100">
                {avatarBusy ? '…' : '更换'}
              </span>
            </button>
            <div className="min-w-0 flex-1 pt-0.5">
              <h2 className="text-[16px] font-semibold text-[#1f1f1f]">个人资料</h2>
              <p className="mt-0.5 truncate text-[14px] text-[#8b919a]">{data.email}</p>
              <div className="mt-2 flex flex-wrap gap-3 text-[14px]">
                <button
                  type="button"
                  disabled={avatarBusy}
                  onClick={() => fileRef.current?.click()}
                  className="text-[var(--color-primary)] hover:underline"
                >
                  {data.has_avatar ? '更换头像' : '上传头像'}
                </button>
                {data.has_avatar ? (
                  <button
                    type="button"
                    disabled={avatarBusy}
                    onClick={() => setRemoveAvatarOpen(true)}
                    className="text-[#8b919a] hover:text-[var(--color-destructive)]"
                  >
                    移除
                  </button>
                ) : null}
              </div>
            </div>
          </div>

          <div className="mt-5 space-y-3.5">
            <div>
              <Label htmlFor="nickname" className="text-[14px] text-[#6b7280]">
                昵称
              </Label>
              <Input
                id="nickname"
                className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                value={nickname}
                maxLength={64}
                placeholder={data.email}
                onChange={(e) => setNickname(e.target.value)}
              />
              <p className="mt-1 text-[13px] text-[#a0a6b0]">默认等于绑定邮箱</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label htmlFor="phone" className="text-[14px] text-[#6b7280]">
                  手机号
                </Label>
                <Input
                  id="phone"
                  className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                  value={phone}
                  maxLength={32}
                  placeholder="未填写"
                  onChange={(e) => setPhone(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="company" className="text-[14px] text-[#6b7280]">
                  公司
                </Label>
                <Input
                  id="company"
                  className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                  value={company}
                  maxLength={120}
                  placeholder="未填写"
                  onChange={(e) => setCompany(e.target.value)}
                />
              </div>
            </div>
            <div>
              <Label htmlFor="address" className="text-[14px] text-[#6b7280]">
                地址
              </Label>
              <Input
                id="address"
                className="mt-1.5 h-9 rounded-lg border-[#e6e8ec] bg-[#fafbfc] focus-visible:bg-white"
                value={address}
                maxLength={200}
                placeholder="未填写"
                onChange={(e) => setAddress(e.target.value)}
              />
            </div>
          </div>

          <div className="mt-5 flex items-center justify-between gap-3 border-t border-[#f0f1f3] pt-4">
            <button
              type="button"
              className="text-[13px] text-[#b0b5bd] hover:text-[#8b919a]"
              onClick={() => setShowAdvanced((v) => !v)}
            >
              {showAdvanced ? '收起高级信息' : '高级信息'}
            </button>
            <Button variant="ink" size="sm" onClick={saveProfile} disabled={busy}>
              {busy ? '保存中…' : '保存资料'}
            </Button>
          </div>
          {showAdvanced ? (
            <p className="mt-2 truncate font-mono text-[12px] text-[#b0b5bd]">
              组织 ID：{data.organization_id}
            </p>
          ) : null}
        </section>

        {/* Right: plan / points — fills the other half */}
        <section className="rounded-2xl border border-[#e8eaed] bg-white p-5 md:p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-semibold text-[#1f1f1f]">档位与积分</h2>
              <p className="mt-0.5 text-[14px] text-[#8b919a]">
                {planLabel(plan)} · 档位 {planTier(plan)}
              </p>
            </div>
            <Button
              variant="ink"
              size="sm"
              onClick={requestUpgrade}
              disabled={busy || !next}
              title={!next ? upgradeLabel : undefined}
            >
              {busy ? '升级中…' : upgradeLabel}
            </Button>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-[#f7f8fa] px-4 py-3">
              <div className="text-[13px] text-[#8b919a]">积分</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums tracking-tight text-[#1f1f1f]">
                {points}
              </div>
              <p className="mt-1 text-[13px] text-[#a0a6b0]">
                {earnedToday ? '今日已积 1 分' : '今日发信可 +1'}
              </p>
            </div>
            <div className="rounded-xl bg-[#f7f8fa] px-4 py-3">
              <div className="mb-1 flex justify-between text-[13px] text-[#8b919a]">
                <span>邮箱占用</span>
                <span className="tabular-nums text-[#1f1f1f]">
                  {data.inbox_count}/{s.max_inboxes}
                </span>
              </div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-[#e4e7ec]">
                <div
                  className="h-full rounded-full bg-[var(--color-primary)]"
                  style={{ width: `${inboxPct}%` }}
                />
              </div>
              <p className="mt-2 text-[13px] text-[#a0a6b0]">@{data.mail_domain}</p>
            </div>
          </div>

          <ul className="mt-4 divide-y divide-[#f0f1f3] rounded-xl border border-[#eef0f3]">
            {limits.map((item) => (
              <li
                key={item.label}
                className="flex items-baseline justify-between gap-3 px-4 py-2.5"
              >
                <div className="min-w-0">
                  <span className="text-[15px] text-[#1f1f1f]">{item.label}</span>
                  <span className="ml-2 text-[13px] text-[#b0b5bd]">{item.hint}</span>
                </div>
                <span className="shrink-0 text-[16px] font-semibold tabular-nums text-[#1f1f1f]">
                  {item.value}
                </span>
              </li>
            ))}
          </ul>

          <p className="mt-4 text-[13px] leading-relaxed text-[#8b919a]">
            积分初始 0；每天成功发信积 1 分。Free→Pro 需 1 分，Pro→Business 需 7 分。日发送 /
            存储可在邮箱管理中分配。
          </p>
        </section>
      </motion.div>

      <AvatarCropDialog
        open={Boolean(cropFile)}
        file={cropFile}
        busy={avatarBusy}
        onClose={() => {
          setCropFile(null)
          if (fileRef.current) fileRef.current.value = ''
        }}
        onConfirm={uploadCroppedAvatar}
      />

      <ConfirmDialog
        open={upgradeOpen && Boolean(next)}
        busy={busy}
        title="确认升级"
        description={
          next
            ? `确认花费 ${next.cost} 积分升级到 ${planLabel(next.to)}？\n当前积分 ${points} → ${points - next.cost}`
            : ''
        }
        confirmLabel="确认升级"
        onClose={() => setUpgradeOpen(false)}
        onConfirm={() => void onUpgrade()}
      />
      <ConfirmDialog
        open={removeAvatarOpen}
        destructive
        busy={avatarBusy}
        title="移除头像"
        description="确定移除当前头像？侧栏将改回字母占位。"
        confirmLabel="移除"
        onClose={() => setRemoveAvatarOpen(false)}
        onConfirm={() => void removeAvatar()}
      />
    </div>
  )
}
