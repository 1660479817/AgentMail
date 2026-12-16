import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { BrandLogo } from '@/components/BrandLogo'
import { BrandMark } from '@/components/BrandMark'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { LangSwitch } from '@/components/ui/lang-switch'
import { ownerApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useMarketingLang } from '@/marketing/useMarketingLang'
import { useAuthHydrated, useAuthStore } from '@/store/auth'
import { listActiveDevices, useDevicesStore } from '@/store/devices'

/** 对外联系；与首页联系区保持一致 */
const SUPPORT_EMAIL = 'litongping@perfxlab.com'

const fieldClass = 'h-11 px-3.5 text-base'
const fieldInvalidClass =
  'h-11 border-danger px-3.5 text-base focus-visible:border-danger focus-visible:ring-danger/20'

function isPlatformMailbox(email: string) {
  const domain = email.split('@')[1]?.trim().toLowerCase()
  return domain === 'llmworld.net'
}

function loginErrorMessage(
  err: unknown,
  t: ReturnType<typeof useMarketingLang>['t'],
  fallback: 'send' | 'verify',
): { text: string; wait?: number } {
  const status = (err as { status?: number }).status
  const payload = (
    err as {
      payload?: { message?: string; code?: string; retry_after_seconds?: number }
    }
  ).payload
  const code = payload?.code
  const e = t.login.errors

  if (status === 429 || code === 'owner_otp_rate_limited') {
    const wait = payload?.retry_after_seconds ?? 60
    if (code === 'owner_otp_daily_limit') {
      return { text: e.dailyLimit, wait }
    }
    return { text: e.rateLimited.replace('{n}', String(wait)), wait }
  }
  if (code === 'owner_otp_daily_limit') return { text: e.dailyLimit }
  if (code === 'invalid_email_format') return { text: e.invalidEmail }
  if (code === 'email_domain_undeliverable') return { text: e.undeliverable }
  if (code === 'human_email_platform_domain') return { text: e.platformDomain }
  if (code === 'otp_missing') return { text: e.otpMissing }
  if (code === 'otp_invalid') return { text: e.otpInvalid }
  if (code === 'otp_expired') return { text: e.otpExpired }
  if (code === 'otp_attempts_exceeded') return { text: e.otpAttempts }
  if (code === 'otp_send_failed') return { text: e.otpSendFailed }
  if (status && status >= 500) return { text: e.generic }
  return { text: fallback === 'send' ? e.sendFailed : e.generic }
}

export function LoginPage() {
  const token = useAuthStore((s) => s.token)
  const setSession = useAuthStore((s) => s.setSession)
  const authHydrated = useAuthHydrated()
  const { lang, setLang, t } = useMarketingLang()
  const feedbackId = useId()
  const [searchParams] = useSearchParams()

  const [email, setEmail] = useState(() => {
    const q = searchParams.get('email')?.trim() || ''
    return q.includes('@') ? q : ''
  })
  const [otp, setOtp] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const [sending, setSending] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)
  const [cooldown, setCooldown] = useState(0)
  const [trustDevice, setTrustDevice] = useState(false)
  const [deviceBusy, setDeviceBusy] = useState<string | null>(null)
  const [deviceError, setDeviceError] = useState<string | null>(null)
  const devices = useDevicesStore((s) => s.devices)
  const rememberDevice = useDevicesStore((s) => s.rememberDevice)
  const removeByToken = useDevicesStore((s) => s.removeByToken)
  const [devicesReady, setDevicesReady] = useState(() =>
    useDevicesStore.persist.hasHydrated(),
  )

  useEffect(() => {
    if (useDevicesStore.persist.hasHydrated()) {
      setDevicesReady(true)
      return
    }
    return useDevicesStore.persist.onFinishHydration(() => setDevicesReady(true))
  }, [])

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = setTimeout(() => setCooldown((c) => c - 1), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])

  // Override marketing homepage title while on /login
  useEffect(() => {
    document.title = lang === 'zh' ? '登录 — AgentPost' : 'Sign in — AgentPost'
  }, [lang])

  if (!authHydrated) {
    return <div className="min-h-screen bg-[#0a0a0a]" aria-hidden />
  }

  if (token) return <Navigate to="/home" replace />

  async function requestCode() {
    setError(null)
    setInfo(null)
    const addr = email.trim()
    if (!addr || !addr.includes('@')) {
      setError(t.login.invalidEmail)
      return
    }
    if (isPlatformMailbox(addr)) {
      setError(t.login.errors.platformDomain)
      return
    }
    setSending(true)
    try {
      const res = await ownerApi.requestOtp(addr)
      setCodeSent(true)
      setCooldown(res.cooldown_seconds ?? 60)
      setInfo(t.login.codeSent)
    } catch (err) {
      const mapped = loginErrorMessage(err, t, 'send')
      if (mapped.wait != null) setCooldown(mapped.wait)
      setError(mapped.text)
    } finally {
      setSending(false)
    }
  }

  async function verify(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const addr = email.trim()
    if (!addr || !addr.includes('@')) {
      setError(t.login.invalidEmail)
      return
    }
    if (isPlatformMailbox(addr)) {
      setError(t.login.errors.platformDomain)
      return
    }
    if (!codeSent) {
      await requestCode()
      return
    }
    if (otp.trim().length !== 6) {
      setError(t.login.invalidOtp)
      return
    }
    setVerifying(true)
    try {
      const res = await ownerApi.verifyOtp(addr, otp.trim())
      if (trustDevice && res.device_token) {
        rememberDevice({
          email: res.email || addr,
          device_token: res.device_token,
          device_expires_at: res.device_expires_at || '',
        })
      }
      setSession(res.owner_session, res.email)
    } catch (err) {
      setError(loginErrorMessage(err, t, 'verify').text)
    } finally {
      setVerifying(false)
    }
  }

  const codeBtnLabel = sending
    ? t.login.sending
    : cooldown > 0
      ? t.login.resendIn.replace('{n}', String(cooldown))
      : codeSent
        ? t.login.resend
        : t.login.getCode

  const primaryLabel = !codeSent
    ? sending
      ? t.login.sending
      : t.login.continue
    : verifying
      ? t.login.submitting
      : t.login.submit

  const emailInvalid =
    error === t.login.invalidEmail ||
    error === t.login.errors.invalidEmail ||
    error === t.login.errors.undeliverable ||
    error === t.login.errors.platformDomain

  const otpInvalid =
    codeSent &&
    (error === t.login.invalidOtp ||
      error === t.login.errors.otpInvalid ||
      error === t.login.errors.otpExpired ||
      error === t.login.errors.otpMissing ||
      error === t.login.errors.otpAttempts)

  const showSupportEscape =
    codeSent ||
    error === t.login.errors.undeliverable ||
    error === t.login.errors.otpSendFailed ||
    error === t.login.errors.sendFailed

  const trusted = devicesReady ? listActiveDevices(devices) : []

  async function continueAs(deviceToken: string) {
    setDeviceError(null)
    setError(null)
    setDeviceBusy(deviceToken)
    try {
      const res = await ownerApi.loginDevice(deviceToken)
      if (res.device_token && res.device_expires_at) {
        rememberDevice({
          email: res.email,
          device_token: res.device_token,
          device_expires_at: res.device_expires_at,
        })
      }
      setSession(res.owner_session, res.email)
    } catch {
      removeByToken(deviceToken)
      setDeviceError(t.login.deviceLoginFailed)
    } finally {
      setDeviceBusy(null)
    }
  }

  return (
    <div
      data-theme="paper"
      className="relative min-h-screen lg:grid lg:grid-cols-[minmax(320px,42%)_minmax(0,1fr)]"
    >
      {/* 左：浅底 + 带大边框的登录卡片 */}
      <section className="relative z-10 flex min-h-screen flex-col bg-paper-100 text-text-1">
        <header className="flex items-center justify-between gap-3 px-6 pt-6 md:px-10 lg:px-12">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-[13px] text-text-3 transition-colors hover:text-text-1"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {t.login.back}
          </Link>
          <LangSwitch lang={lang} onChange={setLang} />
        </header>

        <div className="flex flex-1 flex-col justify-center px-5 py-10 sm:px-8 md:px-10 lg:px-12">
          <div className="mx-auto w-full max-w-[400px] rounded-xl border border-line bg-white p-7 shadow-1 sm:p-9 lg:mx-0">
            {/* 移动端品牌露出（桌面有右侧大标） */}
            <div className="mb-8 lg:hidden">
              <BrandLogo tone="light" tag="" size="sm" />
              <p className="mt-2 text-[13px] leading-relaxed text-text-3">
                {t.login.panelTagline}
              </p>
            </div>

            <h1 className="text-[24px] font-semibold leading-[30px] tracking-tight text-text-1">
              {t.login.title}
            </h1>
            {t.login.desc ? (
              <p className="mt-2 text-base leading-relaxed text-text-2">{t.login.desc}</p>
            ) : null}
            <p className="mt-2 text-[13px] leading-relaxed text-text-3">{t.login.emailHint}</p>

            {trusted.length > 0 ? (
              <div className="mt-8 space-y-2">
                {trusted.map((d) => (
                  <Button
                    key={d.device_token}
                    type="button"
                    variant="outline"
                    className="h-11 w-full justify-between text-base"
                    disabled={Boolean(deviceBusy) || verifying}
                    onClick={() => void continueAs(d.device_token)}
                  >
                    <span className="truncate">
                      {deviceBusy === d.device_token
                        ? t.login.submitting
                        : t.login.continueAs.replace('{email}', d.email)}
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 opacity-70" />
                  </Button>
                ))}
                {deviceError ? (
                  <p role="alert" className="text-[13px] leading-snug text-danger">
                    {deviceError}
                  </p>
                ) : null}
                <p className="pt-2 text-center text-[12px] text-text-3">{t.login.orEmail}</p>
              </div>
            ) : null}

            <form className={cn('space-y-5', trusted.length > 0 ? 'mt-4' : 'mt-8')} onSubmit={verify} noValidate>
              <div className="space-y-2">
                <label htmlFor="email" className="block text-[13px] font-medium leading-[18px] text-text-2">
                  {t.login.email}
                </label>
                <Input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder={t.login.emailPlaceholder}
                  className={cn(fieldClass, emailInvalid && fieldInvalidClass)}
                  value={email}
                  aria-invalid={emailInvalid || undefined}
                  aria-describedby={feedbackId}
                  onChange={(e) => {
                    setEmail(e.target.value)
                    if (codeSent) {
                      setCodeSent(false)
                      setOtp('')
                      setInfo(null)
                    }
                  }}
                />
              </div>

              {codeSent ? (
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor="otp" className="block text-[13px] font-medium leading-[18px] text-text-2">
                      {t.login.otp}
                    </label>
                    <button
                      type="button"
                      disabled={sending || cooldown > 0}
                      onClick={requestCode}
                      className="text-[12px] font-medium text-text-3 transition-colors hover:text-text-1 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {codeBtnLabel}
                    </button>
                  </div>
                  <Input
                    id="otp"
                    name="otp"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="123456"
                    className={cn(fieldClass, otpInvalid && fieldInvalidClass)}
                    value={otp}
                    autoFocus
                    aria-invalid={otpInvalid || undefined}
                    aria-describedby={feedbackId}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  />
                </div>
              ) : null}

              <label className="flex items-start gap-2 text-[13px] leading-snug text-text-2">
                <input
                  type="checkbox"
                  className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-action)]"
                  checked={trustDevice}
                  onChange={(e) => setTrustDevice(e.target.checked)}
                />
                <span>{t.login.trustDevice}</span>
              </label>

              <div id={feedbackId} className="min-h-5" aria-live="polite">
                {error ? (
                  <p role="alert" className="text-[13px] leading-snug text-danger">
                    {error}
                  </p>
                ) : info ? (
                  <p className="text-[13px] leading-snug text-text-3">{info}</p>
                ) : null}
              </div>

              <Button
                type="submit"
                className="h-11 w-full text-base"
                disabled={sending || verifying}
              >
                {primaryLabel}
                {!sending && !verifying ? <ArrowRight className="h-4 w-4 opacity-80" /> : null}
              </Button>
            </form>

            <p className="mt-8 text-[12px] leading-relaxed text-text-3">{t.login.footnote}</p>

            {showSupportEscape ? (
              <p className="mt-3 text-[12px] leading-relaxed text-text-3">
                <a
                  href={`mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
                    lang === 'zh' ? '收不到登录验证码' : 'Login code not received',
                  )}`}
                  className="font-medium text-text-2 underline decoration-line underline-offset-2 transition-colors hover:text-text-1"
                >
                  {t.login.noCodeHelp}
                </a>
              </p>
            ) : null}
          </div>
        </div>
      </section>

      {/* 右：深色品牌区 */}
      <aside className="relative hidden overflow-hidden bg-[#0a0a0a] lg:block" aria-hidden>
        <div
          className="pointer-events-none absolute inset-0 opacity-80"
          style={{
            background:
              'radial-gradient(ellipse 70% 55% at 50% 45%, rgba(255,255,255,0.06), transparent 70%)',
          }}
        />

        <div className="relative z-10 flex h-full min-h-screen flex-col items-center justify-center px-12">
          <BrandMark
            tone="dark"
            hd
            className="h-[min(52vh,420px)] w-[min(52vh,420px)]"
          />
          <p className="mt-10 max-w-md text-center text-[16px] font-medium leading-snug tracking-tight text-white/70">
            {t.login.panelTagline}
          </p>
          <p className="mt-4 text-center text-[12px] font-medium tracking-[0.04em] text-white/45">
            {t.login.trustLine}
          </p>
        </div>
      </aside>
    </div>
  )
}
