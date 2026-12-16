import { type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { AgentConnectPanel } from '@/components/AgentConnectPanel'
import { apiFetch } from '@/lib/api'
import { copy as marketingCopy, type Lang } from '@/marketing/i18n'
import { useMarketingLang } from '@/marketing/useMarketingLang'
import { useAuthStore } from '@/store/auth'

export {
  agentConnectBaseUrl,
  agentConnectDocUrl,
  agentConnectPrompt,
  agentConnectShortPrompt,
  agentLlmsTxtUrl,
  agentOnboardingUrl,
} from '@/components/agentConnect'

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function ModalShell({
  title,
  desc,
  onClose,
  children,
  footer,
  wide,
  closeLabel = 'Close',
}: {
  title: string
  desc?: ReactNode
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  wide?: boolean
  closeLabel?: string
}) {
  const titleId = useId()
  const descId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const panel = panelRef.current
    panel?.focus()

    function focusables() {
      if (!panel) return []
      return Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
        (el) => !el.hasAttribute('disabled'),
      )
    }

    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        onCloseRef.current()
        return
      }
      if (e.key !== 'Tab' || !panel) return
      const nodes = focusables()
      if (!nodes.length) {
        e.preventDefault()
        panel.focus()
        return
      }
      const first = nodes[0]
      const last = nodes[nodes.length - 1]
      const active = document.activeElement
      if (e.shiftKey && (active === first || !panel.contains(active))) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && active === last) {
        e.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = prevOverflow
      previouslyFocused?.focus?.()
    }
  }, [])

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink-950/45 p-0 backdrop-blur-[2px] sm:items-center sm:p-6"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCloseRef.current()
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={desc ? descId : undefined}
        tabIndex={-1}
        className={`relative flex max-h-[min(94vh,840px)] w-full flex-col overflow-hidden overscroll-contain rounded-t-xl bg-white shadow-2 outline-none sm:rounded-xl ${wide ? 'max-w-[720px]' : 'max-w-[440px]'}`}
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-line px-6 pb-4 pt-5 sm:px-7 sm:pt-6">
          <div className="min-w-0 pr-2">
            <h2
              id={titleId}
              className="text-xl font-semibold leading-[26px] tracking-tight text-text-1"
            >
              {title}
            </h2>
            {desc ? (
              <div id={descId} className="mt-1 text-[13px] leading-[18px] text-text-3">
                {desc}
              </div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => onCloseRef.current()}
            className="shrink-0 rounded-full p-2 text-text-3 transition-colors hover:bg-paper-100 hover:text-text-1"
            aria-label={closeLabel}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 py-5 sm:px-7">
          {children}
        </div>
        {footer ? (
          <div className="shrink-0 border-t border-line bg-paper-50 px-6 py-4 sm:px-7">{footer}</div>
        ) : null}
      </div>
    </div>
  )
}

export function AgentConnectModal({
  open,
  onClose,
  baseUrl,
  ownerEmail,
  inboxEmail,
  inboxId,
  apiKey: apiKeyProp,
  lang: langProp,
}: {
  open: boolean
  onClose: () => void
  baseUrl?: string
  /** Prefill / lock owner email (console). Marketing asks in the modal. */
  ownerEmail?: string | null
  inboxEmail?: string
  /** When set with an owner session, fetch and embed the inbox API key. */
  inboxId?: string | null
  /** Optional preloaded key (skips fetch). */
  apiKey?: string | null
  /** Override marketing lang (console should pass `zh`). */
  lang?: Lang
}) {
  const { lang: marketingLang } = useMarketingLang()
  const lang = langProp ?? marketingLang
  const t = marketingCopy[lang].connect
  const token = useAuthStore((s) => s.token)
  const [apiKey, setApiKey] = useState<string | null>(apiKeyProp || null)
  const [loadingKey, setLoadingKey] = useState(false)

  useEffect(() => {
    if (!open) return
    if (apiKeyProp) {
      setApiKey(apiKeyProp)
      return
    }
    if (!token || !inboxId) {
      setApiKey(null)
      return
    }
    let cancelled = false
    setLoadingKey(true)
    apiFetch<{ api_key: string }>(
      `/v0/extensions/llmworld/owner/inboxes/${encodeURIComponent(inboxId)}/api-key`,
      token,
    )
      .then((res) => {
        if (!cancelled) setApiKey(res.api_key || null)
      })
      .catch(() => {
        if (!cancelled) setApiKey(null)
      })
      .finally(() => {
        if (!cancelled) setLoadingKey(false)
      })
    return () => {
      cancelled = true
    }
  }, [open, apiKeyProp, inboxId, token])

  if (!open) return null

  return (
    <ModalShell
      title={t.title}
      desc={apiKey ? t.descWithKey : t.desc}
      closeLabel={t.close}
      onClose={onClose}
      wide
    >
      {loadingKey ? (
        <p className="text-sm text-[var(--color-muted-foreground)]">{t.loadingKey}</p>
      ) : (
        <AgentConnectPanel
          baseUrl={baseUrl}
          ownerEmail={ownerEmail}
          inboxEmail={inboxEmail}
          apiKey={apiKey}
          lang={lang}
          tone="light"
        />
      )}
    </ModalShell>
  )
}
