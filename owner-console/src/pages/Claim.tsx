import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BrandLogo } from '@/components/BrandLogo'
import { toast } from '@/components/Toast'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { LangSwitch } from '@/components/ui/lang-switch'
import { useConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { ownerApi } from '@/lib/api'

type ClaimOk = {
  inbox_id: string
  email: string
  owner_email?: string | null
  api_key: string
  api_key_id: string
  organization_id: string
  base_url: string
  message?: string
}

function cacheKey(token: string) {
  return `llmworld-claim:${token}`
}

function errorCode(err: unknown): string | undefined {
  const payload = (err as { payload?: { code?: string } }).payload
  return payload?.code
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    /* fallback below */
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.left = '-9999px'
    ta.style.top = '0'
    document.body.appendChild(ta)
    ta.focus()
    ta.select()
    ta.setSelectionRange(0, text.length)
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}

export function ClaimPage() {
  const { token = '' } = useParams()
  const t = useConsoleCopy()
  const { lang, setLang } = useLang()
  const [data, setData] = useState<ClaimOk | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const claimMessage = useCallback(
    (err: unknown) => {
      const code = errorCode(err)
      if (code === 'claim_used') return t.claim.errUsed
      if (code === 'claim_expired') return t.claim.errExpired
      if (code === 'claim_not_found') return t.claim.errNotFound
      return t.claim.claimFailed
    },
    [t.claim],
  )

  useEffect(() => {
    if (!token) return
    const key = cacheKey(token)
    try {
      const cached = sessionStorage.getItem(key)
      if (cached) {
        const parsed = JSON.parse(cached) as {
          ok?: ClaimOk
          error?: string
          status?: number
        }
        if (parsed.ok) {
          setData(parsed.ok)
          setError(null)
          return
        }
        // Only deterministic client errors stay cached. Drop legacy 5xx/network caches.
        if (parsed.error && parsed.status && parsed.status >= 400 && parsed.status < 500) {
          setError(parsed.error)
          setData(null)
          return
        }
        sessionStorage.removeItem(key)
      }
    } catch {
      /* ignore */
    }

    let cancelled = false
    ;(async () => {
      try {
        const res = await ownerApi.claim(token)
        if (cancelled) return
        setData(res)
        setError(null)
        sessionStorage.setItem(key, JSON.stringify({ ok: res }))
      } catch (err) {
        const status = (err as { status?: number }).status
        const msg = claimMessage(err)
        if (cancelled) return
        setData(null)
        setError(msg)
        if (status && status >= 400 && status < 500) {
          sessionStorage.setItem(key, JSON.stringify({ error: msg, status }))
        } else {
          try {
            sessionStorage.removeItem(key)
          } catch {
            /* ignore */
          }
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [token, attempt, claimMessage])

  function retryClaim() {
    if (!token) return
    try {
      sessionStorage.removeItem(cacheKey(token))
    } catch {
      /* ignore */
    }
    setError(null)
    setData(null)
    setAttempt((n) => n + 1)
  }

  async function copyKey() {
    if (!data?.api_key) return
    const ok = await copyText(data.api_key)
    if (ok) {
      setCopied(true)
      toast(t.common.copied)
      setTimeout(() => setCopied(false), 2000)
      return
    }
    try {
      const selection = window.getSelection()
      const range = document.createRange()
      const el = document.getElementById('claim-api-key')
      if (el && selection) {
        range.selectNodeContents(el)
        selection.removeAllRanges()
        selection.addRange(range)
      }
    } catch {
      /* ignore */
    }
    toast(t.claim.copyFailed, 'error')
  }

  const loginHref = data?.owner_email
    ? `/login?email=${encodeURIComponent(data.owner_email)}`
    : '/login'

  return (
    <div
      data-theme="paper"
      className="flex min-h-screen flex-col bg-paper-100 px-4 py-4 sm:py-6"
    >
      <header className="mx-auto flex w-full max-w-[560px] items-center justify-between gap-3">
        <Link to="/" className="min-w-0">
          <BrandLogo tone="light" size="sm" tag="" />
        </Link>
        <LangSwitch
          lang={lang}
          onChange={setLang}
          ariaLabel={t.shell.langAria}
          labels={{ en: t.shell.langEn, zh: t.shell.langZh }}
        />
      </header>
      <div className="flex flex-1 items-start justify-center pt-6 sm:items-center sm:py-8">
        <Card className="w-full max-w-[560px]">
          <CardHeader>
            <CardTitle>{t.claim.title}</CardTitle>
            <CardDescription>{t.claim.desc}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!data && !error ? (
              <p className="text-sm text-text-3">{t.claim.claiming}</p>
            ) : null}
            {error ? (
              <div className="space-y-3">
                <p role="alert" className="text-sm text-danger">
                  {error}
                </p>
                <p className="text-sm text-text-3">{t.claim.linkHint}</p>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" onClick={retryClaim}>
                    {t.common.retry}
                  </Button>
                  <Button asChild variant="outline">
                    <Link to="/login">{t.claim.goLogin}</Link>
                  </Button>
                </div>
              </div>
            ) : null}
            {data ? (
              <div className="space-y-4">
                <div>
                  <div className="text-xs text-text-3">{t.claim.inbox}</div>
                  <div className="font-mono text-sm font-medium text-text-1">{data.email}</div>
                </div>
                <div>
                  <div className="text-xs text-text-3">{t.claim.baseUrl}</div>
                  <div className="font-mono text-sm text-text-1">{data.base_url}</div>
                </div>
                <div>
                  <div className="mb-1 text-xs text-text-3">{t.claim.apiKey}</div>
                  <div
                    id="claim-api-key"
                    className="break-all rounded-md border border-line bg-paper-100 p-3 font-mono text-xs text-text-1"
                  >
                    {data.api_key}
                  </div>
                </div>
                <p className="text-sm text-text-3">{t.claim.successNote}</p>
                <div className="flex flex-wrap justify-end gap-2">
                  <Button type="button" onClick={copyKey}>
                    {copied ? t.common.copied : t.claim.copyKey}
                  </Button>
                  <Button asChild variant="outline">
                    <Link to={loginHref}>{t.claim.loginConsole}</Link>
                  </Button>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
