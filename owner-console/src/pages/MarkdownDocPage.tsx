import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import { ArrowLeft, Check, Copy, FileText } from 'lucide-react'
import { BrandLogo } from '@/components/BrandLogo'
import { useLang } from '@/i18n/lang'
import type { Lang } from '@/i18n/storage'
import 'github-markdown-css/github-markdown-light.css'
/* 比 github.css 对比更强，接近常见 MD 编辑器预览 */
import 'highlight.js/styles/atom-one-light.css'

/** 允许在浏览器里渲染的公开文档路径（其余一律不当文档页处理）。 */
const DOC_PATH =
  /^\/(?:(?:zh|en)\/[\w.-]+\.md|skills\/llmworld-mail\/(?:SKILL|README)\.md|llms\.txt)$/

export function isPublicDocPath(pathname: string): boolean {
  return DOC_PATH.test(pathname)
}

function resolveDocHref(href: string, fromPath: string): string | null {
  if (href.startsWith('http') || href.startsWith('mailto:') || href.startsWith('#')) return null
  try {
    const abs = new URL(href, `https://agentmail.llmworld.net${fromPath}`).pathname
    return isPublicDocPath(abs) ? abs : null
  } catch {
    return null
  }
}

function readCodeMeta(node: ReactNode): { text: string; lang: string } {
  const extractText = (n: ReactNode): string => {
    if (n == null || typeof n === 'boolean') return ''
    if (typeof n === 'string' || typeof n === 'number') return String(n)
    if (Array.isArray(n)) return n.map(extractText).join('')
    if (typeof n === 'object' && 'props' in n) {
      return extractText((n as { props?: { children?: ReactNode } }).props?.children)
    }
    return ''
  }
  const findLang = (n: ReactNode): string => {
    if (n == null || typeof n !== 'object') return ''
    if (Array.isArray(n)) {
      for (const child of n) {
        const hit = findLang(child)
        if (hit) return hit
      }
      return ''
    }
    if ('props' in n) {
      const props = (n as { props?: { className?: string | string[]; children?: ReactNode } }).props
      const cls = Array.isArray(props?.className)
        ? props.className.join(' ')
        : props?.className || ''
      const m = cls.match(/language-([\w+-]+)/)
      if (m) return m[1]
      return findLang(props?.children)
    }
    return ''
  }
  return { text: extractText(node).replace(/\n$/, ''), lang: findLang(node) }
}

type DocChrome = {
  home: string
  raw: string
  loading: string
  copy: string
  copied: string
  loadFailed: string
  document: string
  docs: string
}

const DOC_CHROME: Record<Lang, DocChrome> = {
  zh: {
    home: '首页',
    raw: '原文',
    loading: '加载中…',
    copy: '复制',
    copied: '已复制',
    loadFailed: '加载失败',
    document: '文档',
    docs: '文档',
  },
  en: {
    home: 'Home',
    raw: 'Raw',
    loading: 'Loading…',
    copy: 'Copy',
    copied: 'Copied',
    loadFailed: 'Failed to load',
    document: 'Document',
    docs: 'Docs',
  },
}

function CodeBlock({
  children,
  copyLabel,
  copiedLabel,
}: {
  children: ReactNode
  copyLabel: string
  copiedLabel: string
}) {
  const [copied, setCopied] = useState(false)
  const { text, lang } = useMemo(() => readCodeMeta(children), [children])

  async function onCopy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      /* ignore */
    }
  }

  return (
    <div className="doc-code-wrap">
      <div className="doc-code-toolbar">
        <span className="doc-code-lang">{lang || 'text'}</span>
        <button
          type="button"
          className="doc-code-copy"
          onClick={() => void onCopy()}
          aria-label={copyLabel}
        >
          {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          <span>{copied ? copiedLabel : copyLabel}</span>
        </button>
      </div>
      <pre>{children}</pre>
    </div>
  )
}

function makeMdComponents(fromPath: string, chrome: DocChrome): Components {
  return {
    a: ({ href, children, ...rest }) => {
      if (!href) return <a {...rest}>{children}</a>
      if (href.startsWith('http') || href.startsWith('mailto:')) {
        return (
          <a href={href} target="_blank" rel="noreferrer" {...rest}>
            {children}
          </a>
        )
      }
      const to = resolveDocHref(href, fromPath)
      if (to) return <Link to={to}>{children}</Link>
      return (
        <a href={href} {...rest}>
          {children}
        </a>
      )
    },
    pre: ({ children }) => (
      <CodeBlock copyLabel={chrome.copy} copiedLabel={chrome.copied}>
        {children}
      </CodeBlock>
    ),
  }
}

const TITLE_FALLBACK: Record<string, string> = {
  '/zh/agent-onboarding.md': 'Agent 开通指南',
  '/en/agent-onboarding.md': 'Agent onboarding',
  '/zh/AgentPost.md': 'API 子集',
  '/en/AgentPost.md': 'API subset',
  '/zh/AgentMail.md': 'API 子集',
  '/en/AgentMail.md': 'API subset',
  '/skills/llmworld-mail/SKILL.md': 'Skill',
  '/skills/llmworld-mail/README.md': 'CLI README',
  '/llms.txt': 'llms.txt',
}

function firstHeading(md: string): string | null {
  const m = md.match(/^#\s+(.+)$/m)
  return m?.[1]?.replace(/\s+/g, ' ').trim() || null
}

/** Strip YAML frontmatter so Skill pages don't render name/description as body. */
function stripFrontmatter(md: string): string {
  if (!md.startsWith('---')) return md
  const end = md.indexOf('\n---', 3)
  if (end < 0) return md
  const after = md.slice(end + 4)
  return after.replace(/^\r?\n/, '')
}

export function MarkdownDocPage() {
  const { pathname } = useLocation()
  const { lang: storedLang } = useLang()
  const pathLang: Lang | null = pathname.startsWith('/zh/')
    ? 'zh'
    : pathname.startsWith('/en/')
      ? 'en'
      : null
  const chrome = DOC_CHROME[pathLang ?? storedLang]
  const [body, setBody] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const allowed = isPublicDocPath(pathname)

  useEffect(() => {
    if (!allowed) return
    let cancelled = false
    setLoading(true)
    setError(null)
    setBody(null)
    // Browser Accept includes text/html → nginx serves SPA shell; ask for markdown
    // so fetch still gets the raw file (and ?raw=1 as fallback).
    fetch(`${pathname}?raw=1`, {
      headers: { Accept: 'text/markdown, text/plain;q=0.9, */*;q=0.8' },
    })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return res.text()
      })
      .then((text) => {
        if (!cancelled) {
          setBody(stripFrontmatter(text))
          setLoading(false)
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : chrome.loadFailed)
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [allowed, pathname, chrome.loadFailed])

  const title = useMemo(() => {
    if (body) return firstHeading(body) || TITLE_FALLBACK[pathname] || pathname
    return TITLE_FALLBACK[pathname] || chrome.document
  }, [body, pathname, chrome.document])

  useEffect(() => {
    if (!allowed) return
    document.title = `${title} — AgentPost`
    return () => {
      document.title = 'AgentPost — A dedicated inbox for your AI assistant'
    }
  }, [allowed, title])

  const sibling =
    pathLang === 'zh'
      ? pathname.replace(/^\/zh\//, '/en/')
      : pathLang === 'en'
        ? pathname.replace(/^\/en\//, '/zh/')
        : null

  const mdComponents = useMemo(
    () => makeMdComponents(pathname, chrome),
    [pathname, chrome],
  )

  if (!allowed) return <Navigate to="/" replace />

  return (
    <div className="doc-shell min-h-screen bg-[#f6f8fa] text-[#1f2328]">
      <header className="sticky top-0 z-20 border-b border-[#d0d7de] bg-[#ffffffee] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-[920px] items-center gap-3 px-4 md:px-6">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-[13px] text-[#656d76] transition-colors hover:text-[#1f2328]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {chrome.home}
          </Link>
          <div className="h-4 w-px bg-[#d0d7de]" />
          <BrandLogo size="sm" tone="light" tag={chrome.docs} />
          <div className="min-w-0 flex-1 truncate text-[13px] text-[#656d76]">{pathname}</div>
          {sibling && isPublicDocPath(sibling) ? (
            <Link to={sibling} className="shrink-0 text-[13px] font-medium text-[#0969da] hover:underline">
              {pathLang === 'zh' ? 'English' : '中文'}
            </Link>
          ) : null}
          <a
            href={`${pathname}?raw=1`}
            className="inline-flex shrink-0 items-center gap-1 text-[13px] text-[#656d76] hover:text-[#1f2328]"
            target="_blank"
            rel="noreferrer"
          >
            <FileText className="h-3.5 w-3.5" />
            {chrome.raw}
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-[920px] px-4 py-8 md:px-6 md:py-10">
        {loading ? (
          <p className="text-[14px] text-[#656d76]">{chrome.loading}</p>
        ) : error ? (
          <div className="rounded-md border border-[#ff818266] bg-[#ffebe9] px-4 py-3 text-[14px] text-[#a40e26]">
            {error}
          </div>
        ) : (
          <div className="overflow-hidden rounded-md border border-[#d0d7de] bg-white">
            <article className="markdown-body doc-md px-5 py-6 md:px-8 md:py-8">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[[rehypeHighlight, { detect: true, ignoreMissing: true }]]}
                components={mdComponents}
              >
                {body || ''}
              </ReactMarkdown>
            </article>
          </div>
        )}
      </main>
    </div>
  )
}
