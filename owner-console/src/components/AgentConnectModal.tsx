import { useState, type ReactNode } from 'react'
import { Copy, X } from 'lucide-react'
import { Button } from '@/components/ui/button'

export function agentConnectDocUrl(baseUrl?: string, lang: 'zh' | 'en' = 'en') {
  const base = (baseUrl || 'https://mail.llmworld.net').replace(/\/$/, '')
  return `${base}/app/${lang}/AgentMail.md`
}

export function agentConnectPrompt(opts: {
  baseUrl?: string
  ownerEmail?: string | null
  inboxEmail?: string
} = {}) {
  const doc = agentConnectDocUrl(opts.baseUrl, 'en')
  let text = `Please read ${doc} and follow the steps to install and configure Agent Mail for me.`
  if (opts.ownerEmail) {
    text += ` Use owner email ${opts.ownerEmail}.`
  }
  if (opts.inboxEmail) {
    text += ` Target Agent mailbox: ${opts.inboxEmail}.`
  }
  return text
}

export function ModalShell({
  title,
  desc,
  onClose,
  children,
  wide,
}: {
  title: string
  desc?: ReactNode
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4">
      <div
        role="dialog"
        className={`relative w-full rounded-2xl bg-white p-6 shadow-2xl ${wide ? 'max-w-lg' : 'max-w-md'}`}
      >
        <button
          type="button"
          onClick={onClose}
          className="absolute right-4 top-4 rounded-md p-1 text-[var(--color-muted-foreground)] hover:bg-[var(--color-muted)]"
          aria-label="关闭"
        >
          <X className="h-4 w-4" />
        </button>
        <h2 className="pr-8 text-lg font-semibold tracking-tight">{title}</h2>
        {desc ? (
          <div className="mt-1.5 text-sm leading-relaxed text-[var(--color-muted-foreground)]">
            {desc}
          </div>
        ) : null}
        <div className="mt-4">{children}</div>
      </div>
    </div>
  )
}

export function AgentConnectModal({
  open,
  onClose,
  prompt,
}: {
  open: boolean
  onClose: () => void
  prompt: string
}) {
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopied(true)
      setError(null)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setError('复制失败，请手动选中提示词复制')
    }
  }

  return (
    <ModalShell
      title="Agent 一键接入"
      desc="请将以下提示词发送到 Agent 的对话窗口，根据引导完成注册账号和配置。"
      onClose={() => {
        setCopied(false)
        setError(null)
        onClose()
      }}
      wide
    >
      {error ? (
        <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
      ) : null}
      <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-xl bg-[#f5f6f8] px-4 py-3 text-[13px] leading-relaxed text-[#333]">
        {prompt}
      </pre>
      <Button variant="ink" className="mt-5 h-11 w-full text-[15px]" onClick={copy}>
        <Copy className="h-4 w-4" />
        {copied ? '已复制' : '复制提示词'}
      </Button>
    </ModalShell>
  )
}
