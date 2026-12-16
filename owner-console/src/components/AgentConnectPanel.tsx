import { useEffect, useMemo, useState } from 'react'
import { Copy } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  agentConnectPrompt,
  detectDocMirror,
  guessDocMirror,
  type DocMirror,
} from '@/components/agentConnect'
import { copy as marketingCopy, type Lang } from '@/marketing/i18n'
import { cn } from '@/lib/utils'

export type AgentConnectPanelTone = 'light' | 'dark'

export function AgentConnectPanel({
  baseUrl,
  ownerEmail,
  inboxEmail,
  apiKey,
  lang,
  tone = 'light',
  showSteps = true,
  className,
}: {
  baseUrl?: string
  /** When set (console), embed in prompt. Never shown as an input. */
  ownerEmail?: string | null
  inboxEmail?: string
  /** When set (console), embed API key so the agent can configure immediately. */
  apiKey?: string | null
  lang: Lang
  tone?: AgentConnectPanelTone
  showSteps?: boolean
  className?: string
}) {
  const t = marketingCopy[lang].connect
  const lockedEmail = (ownerEmail || '').trim()
  const lockedKey = (apiKey || '').trim()
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [mirror, setMirror] = useState<DocMirror>(() => guessDocMirror())

  useEffect(() => {
    setCopied(false)
    setError(null)
  }, [lockedEmail, lockedKey, lang, inboxEmail])

  useEffect(() => {
    let cancelled = false
    void detectDocMirror().then((m) => {
      if (!cancelled) setMirror(m)
    })
    return () => {
      cancelled = true
    }
  }, [])

  const prompt = useMemo(
    () =>
      agentConnectPrompt({
        baseUrl,
        ownerEmail: lockedEmail || null,
        inboxEmail,
        apiKey: lockedKey || null,
        lang,
        mirror,
      }),
    [baseUrl, lockedEmail, lockedKey, inboxEmail, lang, mirror],
  )

  const dark = tone === 'dark'
  const withKey = Boolean(lockedKey)

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopied(true)
      setError(null)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setError(t.copyFailed)
    }
  }

  return (
    <div className={cn(className)}>
      {showSteps ? (
        <ol
          className={cn(
            'mb-4 space-y-2 rounded-xl px-4 py-3 text-sm leading-relaxed',
            dark ? 'bg-white/[0.05] text-white/60' : 'bg-[#f7f8fa] text-[#4b5563]',
          )}
        >
          <li>
            <span className={cn('font-medium', dark ? 'text-white/90' : 'text-[#1f1f1f]')}>1.</span>{' '}
            {t.step1}
          </li>
          <li>
            <span className={cn('font-medium', dark ? 'text-white/90' : 'text-[#1f1f1f]')}>2.</span>{' '}
            {t.step2}
          </li>
          <li>
            <span className={cn('font-medium', dark ? 'text-white/90' : 'text-[#1f1f1f]')}>3.</span>{' '}
            {withKey ? t.step3WithKey : t.step3}
          </li>
          {!withKey ? (
            <li>
              <span className={cn('font-medium', dark ? 'text-white/90' : 'text-[#1f1f1f]')}>
                4.
              </span>{' '}
              {t.step4}
            </li>
          ) : null}
        </ol>
      ) : null}

      {error ? (
        <p
          className={cn(
            'mb-3 text-sm',
            dark ? 'text-red-300' : 'text-[var(--color-destructive)]',
          )}
        >
          {error}
        </p>
      ) : null}

      <pre
        className={cn(
          'max-h-72 overflow-auto whitespace-pre-wrap rounded-xl px-4 py-3 font-mono text-[13px] leading-relaxed',
          dark
            ? 'border border-white/10 bg-[#0c0c0c] text-white/75'
            : 'bg-[#f5f6f8] text-[#333]',
        )}
      >
        {prompt}
      </pre>

      <Button
        variant={dark ? 'default' : 'ink'}
        className={cn(
          'mt-5 h-11 w-full text-[16px]',
          dark && 'bg-white text-[#0a0a0a] hover:bg-white/90',
        )}
        onClick={copy}
      >
        <Copy className="h-4 w-4" />
        {copied ? t.copied : t.copy}
      </Button>
    </div>
  )
}
