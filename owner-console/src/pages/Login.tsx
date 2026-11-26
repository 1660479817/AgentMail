import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { motion } from 'motion/react'
import { ArrowRight, X } from 'lucide-react'
import {
  AgentConnectModal,
  agentConnectPrompt,
} from '@/components/AgentConnectModal'
import { LoginEarthScene } from '@/components/LoginEarthScene'
import { ownerApi } from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import {
  listActiveDevices,
  useDevicesStore,
  type TrustedDevice,
} from '@/store/devices'

const fieldClass =
  'box-border h-12 w-full rounded-xl border border-white/10 bg-black/25 px-3 text-[15px] leading-none text-white outline-none placeholder:text-white/25 focus:border-[#1A73E8] focus:ring-0'

function maskEmail(email: string) {
  const [local, domain] = email.split('@')
  if (!domain) return email
  if (local.length <= 2) return `${local[0] || '*'}***@${domain}`
  return `${local.slice(0, 2)}***@${domain}`
}

export function LoginPage() {
  const token = useAuthStore((s) => s.token)
  const setSession = useAuthStore((s) => s.setSession)
  const devices = useDevicesStore((s) => s.devices)
  const rememberDevice = useDevicesStore((s) => s.rememberDevice)
  const removeByToken = useDevicesStore((s) => s.removeByToken)
  const activeDevices = useMemo(() => listActiveDevices(devices), [devices])

  const [email, setEmail] = useState('')
  const [otp, setOtp] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const [sending, setSending] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [quickEmail, setQuickEmail] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)
  const [cooldown, setCooldown] = useState(0)
  const [connectOpen, setConnectOpen] = useState(false)

  useEffect(() => {
    if (cooldown <= 0) return
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000)
    return () => clearTimeout(t)
  }, [cooldown])

  if (token) return <Navigate to="/" replace />

  function applyLogin(res: {
    owner_session: string
    email: string
    device_token?: string
    device_expires_at?: string
  }) {
    if (res.device_token && res.device_expires_at) {
      rememberDevice({
        email: res.email,
        device_token: res.device_token,
        device_expires_at: res.device_expires_at,
      })
    }
    setSession(res.owner_session, res.email)
  }

  async function requestCode() {
    setError(null)
    setInfo(null)
    const addr = email.trim()
    if (!addr || !addr.includes('@')) {
      setError('请输入有效的外部邮箱')
      return
    }
    setSending(true)
    try {
      const res = await ownerApi.requestOtp(addr)
      setCodeSent(true)
      setCooldown(res.cooldown_seconds ?? 60)
      setInfo('验证码已发送，请查收邮箱')
    } catch (err) {
      const status = (err as { status?: number }).status
      const payload = (
        err as {
          payload?: { message?: string; code?: string; retry_after_seconds?: number }
        }
      ).payload
      const code = payload?.code
      if (status === 429) {
        const wait = payload?.retry_after_seconds ?? 60
        setCooldown(wait)
        setError(payload?.message || `请等待 ${wait} 秒后再请求验证码`)
      } else if (code === 'invalid_email_format') {
        setError(payload?.message || '邮箱格式不正确')
      } else if (code === 'email_domain_undeliverable') {
        setError(payload?.message || '该邮箱域名无法接收邮件，请检查是否拼写错误')
      } else if (code === 'human_email_platform_domain') {
        setError(payload?.message || '请使用外部邮箱登录')
      } else if (code === 'owner_email_not_bound' || status === 404) {
        setError(payload?.message || '该邮箱尚未绑定，请先「Agent 一键接入」')
      } else {
        setError(err instanceof Error ? err.message : '发送失败')
      }
    } finally {
      setSending(false)
    }
  }

  async function verify(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const addr = email.trim()
    if (!addr || !addr.includes('@')) {
      setError('请输入有效的外部邮箱')
      return
    }
    if (otp.trim().length !== 6) {
      setError('请输入 6 位验证码')
      return
    }
    setVerifying(true)
    try {
      const res = await ownerApi.verifyOtp(addr, otp.trim())
      applyLogin(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : '验证失败')
    } finally {
      setVerifying(false)
    }
  }

  async function quickLogin(device: TrustedDevice) {
    setError(null)
    setInfo(null)
    setQuickEmail(device.email)
    try {
      const res = await ownerApi.loginDevice(device.device_token)
      applyLogin(res)
    } catch (err) {
      removeByToken(device.device_token)
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || '此设备绑定已失效，请重新用验证码登录')
    } finally {
      setQuickEmail(null)
    }
  }

  async function forgetDevice(device: TrustedDevice) {
    setError(null)
    try {
      await ownerApi.revokeDevice(device.device_token)
    } catch {
      /* local remove anyway */
    }
    removeByToken(device.device_token)
    setInfo('已移除此设备绑定')
  }

  const codeBtnLabel = sending
    ? '发送中'
    : cooldown > 0
      ? `${cooldown}s`
      : codeSent
        ? '重新发送'
        : '获取验证码'

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#0d0d0d]">
      <LoginEarthScene />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 z-[1]"
        style={{
          background:
            'radial-gradient(ellipse 70% 65% at 50% 45%, rgba(13,13,13,0.25) 0%, rgba(13,13,13,0.72) 72%, rgba(13,13,13,0.9) 100%),' +
            'linear-gradient(90deg, rgba(13,13,13,0.55) 0%, transparent 28%, transparent 72%, rgba(13,13,13,0.55) 100%)',
        }}
      />

      <div className="relative z-10 flex min-h-screen flex-col">
        <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col items-center justify-center gap-12 px-8 py-10 md:px-10 lg:flex-row lg:items-center lg:justify-between lg:gap-20 lg:px-12 lg:py-12 xl:gap-24">
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08 }}
            className="w-full max-w-lg lg:max-w-md xl:max-w-lg"
          >
            <h1 className="text-[1.85rem] font-semibold leading-snug tracking-tight text-white md:text-[2.15rem] lg:text-[2.35rem]">
              给 Agent 的专属邮箱
            </h1>
            <p className="mt-3 text-base tracking-wide text-white/50 md:text-[17px]">
              Mailboxes built for agents.
            </p>
          </motion.div>

          <motion.main
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.12 }}
            className="flex w-full justify-center lg:w-auto"
          >
            <div className="w-full max-w-[440px] rounded-2xl border border-white/[0.12] bg-[#12151c]/88 p-8 shadow-[0_24px_60px_-20px_rgba(0,0,0,0.7)] backdrop-blur-xl md:p-10">
              <div className="mb-7">
                <h2 className="text-2xl font-semibold tracking-tight text-white/95">登录</h2>
                <p className="mt-2 text-[15px] leading-relaxed text-white/45">
                  {activeDevices.length > 0
                    ? '可一键登录已绑定本机的账号，或使用验证码'
                    : '使用绑定的外部邮箱接收一次性验证码'}
                </p>
              </div>

              {activeDevices.length > 0 ? (
                <div className="mb-6 space-y-2">
                  <p className="text-[12px] text-white/40">本机已绑定</p>
                  {activeDevices.map((device) => {
                    const busy = quickEmail === device.email
                    return (
                      <div
                        key={device.device_token}
                        className="flex items-center gap-2 rounded-xl border border-white/10 bg-black/20 p-1.5 pl-3"
                      >
                        <button
                          type="button"
                          disabled={!!quickEmail}
                          onClick={() => quickLogin(device)}
                          className="min-w-0 flex-1 truncate text-left text-[14px] font-medium text-white/90 transition-colors hover:text-white disabled:opacity-50"
                        >
                          {busy ? '登录中…' : maskEmail(device.email)}
                        </button>
                        <button
                          type="button"
                          disabled={!!quickEmail}
                          onClick={() => quickLogin(device)}
                          className="shrink-0 rounded-lg bg-[#1A73E8] px-3 py-2 text-[12px] font-medium text-white transition-colors hover:bg-[#1557b0] disabled:opacity-45"
                        >
                          {busy ? '…' : '登录'}
                        </button>
                        <button
                          type="button"
                          title="忘记此设备"
                          disabled={!!quickEmail}
                          onClick={() => forgetDevice(device)}
                          className="shrink-0 rounded-lg p-2 text-white/35 transition-colors hover:bg-white/10 hover:text-white/70 disabled:opacity-45"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )
                  })}
                  <div className="relative py-3">
                    <div className="absolute inset-x-0 top-1/2 border-t border-white/[0.08]" />
                    <span className="relative mx-auto block w-fit bg-[#12151c] px-3 text-[11px] text-white/30">
                      或使用验证码
                    </span>
                  </div>
                </div>
              ) : null}

              <form className="space-y-5" onSubmit={verify}>
                <div className="space-y-2">
                  <label htmlFor="email" className="block text-sm text-white/55">
                    外部邮箱
                  </label>
                  <input
                    id="email"
                    type="email"
                    autoComplete="email"
                    placeholder="you@company.com"
                    className={fieldClass}
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value)
                      setCodeSent(false)
                      setInfo(null)
                    }}
                  />
                </div>

                <div className="space-y-2">
                  <label htmlFor="otp" className="block text-sm text-white/55">
                    验证码
                  </label>
                  <div className="grid h-12 grid-cols-[minmax(0,1fr)_7.5rem] items-stretch gap-2">
                    <input
                      id="otp"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      maxLength={6}
                      placeholder="6 位验证码"
                      className={fieldClass}
                      value={otp}
                      onChange={(e) =>
                        setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))
                      }
                    />
                    <button
                      type="button"
                      disabled={sending || cooldown > 0}
                      onClick={requestCode}
                      className="box-border h-12 w-full rounded-xl border border-white/15 bg-white/[0.06] px-2 text-[13px] font-medium leading-none text-white/80 transition-colors hover:bg-white/[0.1] hover:text-white disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      {codeBtnLabel}
                    </button>
                  </div>
                </div>

                <div className="h-5 overflow-hidden" aria-live="polite">
                  {error ? (
                    <p className="truncate text-[13px] leading-5 text-[#f87171]">{error}</p>
                  ) : info ? (
                    <p className="truncate text-[13px] leading-5 text-white/40">{info}</p>
                  ) : null}
                </div>

                <button
                  type="submit"
                  disabled={verifying || otp.length !== 6}
                  className="box-border h-12 w-full rounded-xl bg-[#1A73E8] text-[15px] font-medium leading-none text-white transition-colors hover:bg-[#1557b0] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {verifying ? '登录中…' : '登录'}
                </button>
              </form>

              <p className="mt-6 text-center text-[11px] leading-relaxed text-white/25">
                验证码登录成功后将自动绑定本机；退出不会清除绑定
              </p>

              <div className="mt-5 border-t border-white/[0.08] pt-5">
                <p className="mb-3 text-center text-[12px] text-white/35">
                  还没有绑定邮箱？
                </p>
                <button
                  type="button"
                  onClick={() => setConnectOpen(true)}
                  className="flex h-11 w-full items-center justify-center gap-2 rounded-xl border border-white/20 bg-white/[0.08] text-[14px] font-medium text-white/85 transition-colors hover:border-white/30 hover:bg-white/[0.12] hover:text-white"
                >
                  Agent 一键接入
                  <ArrowRight className="h-4 w-4 opacity-70" />
                </button>
              </div>
            </div>
          </motion.main>
        </div>
      </div>

      <AgentConnectModal
        open={connectOpen}
        onClose={() => setConnectOpen(false)}
        prompt={agentConnectPrompt()}
      />
    </div>
  )
}
