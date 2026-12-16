import type { Lang } from '@/marketing/i18n'

/** GitHub raw docs — agents can curl without the site SPA. */
export const GITHUB_DOCS_RAW =
  'https://raw.githubusercontent.com/1660479817/AgentMail/main'

/** Gitee raw docs — China mirror (default branch: master). */
export const GITEE_DOCS_RAW =
  'https://gitee.com/litongping/AgentMail/raw/master'

export type DocMirror = 'gitee' | 'github'

const MIRROR_CACHE_KEY = 'agentpost.docMirror.v1'

export function agentConnectBaseUrl(baseUrl?: string) {
  return (baseUrl || 'https://agentmail.llmworld.net').replace(/\/$/, '')
}

export function agentConnectDocUrl(baseUrl?: string, lang: Lang = 'zh') {
  return `${agentConnectBaseUrl(baseUrl)}/${lang}/AgentPost.md`
}

/** Site (human) onboarding URL — marketing / console doc links. */
export function agentOnboardingUrl(baseUrl?: string, lang: Lang = 'zh') {
  return `${agentConnectBaseUrl(baseUrl)}/${lang}/agent-onboarding.md`
}

export function agentLlmsTxtUrl(baseUrl?: string) {
  return `${agentConnectBaseUrl(baseUrl)}/llms.txt`
}

export function docsRawBase(mirror: DocMirror): string {
  return mirror === 'gitee' ? GITEE_DOCS_RAW : GITHUB_DOCS_RAW
}

export function agentOnboardingRawUrl(lang: Lang = 'zh', mirror: DocMirror = 'github') {
  return `${docsRawBase(mirror)}/${lang}/agent-onboarding.md`
}

export function agentLlmsTxtRawUrl(mirror: DocMirror = 'github') {
  return `${docsRawBase(mirror)}/llms.txt`
}

export function agentOnboardingGithubUrl(lang: Lang = 'zh') {
  return agentOnboardingRawUrl(lang, 'github')
}

export function agentOnboardingGiteeUrl(lang: Lang = 'zh') {
  return agentOnboardingRawUrl(lang, 'gitee')
}

export function agentLlmsTxtGithubUrl() {
  return agentLlmsTxtRawUrl('github')
}

export function agentLlmsTxtGiteeUrl() {
  return agentLlmsTxtRawUrl('gitee')
}

/** Fast locale/timezone hint before network probe finishes. */
export function guessDocMirror(): DocMirror {
  if (typeof navigator === 'undefined') return 'github'
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''
    if (/Shanghai|Chongqing|Urumqi|Harbin|Kashgar/.test(tz)) return 'gitee'
  } catch {
    /* ignore */
  }
  const langs = [...(navigator.languages ?? []), navigator.language].filter(Boolean)
  if (langs.some((l) => /^zh(-cn|-hans|-sg)?$/i.test(String(l)))) return 'gitee'
  return 'github'
}

function readCachedMirror(): DocMirror | null {
  try {
    const v = sessionStorage.getItem(MIRROR_CACHE_KEY)
    if (v === 'gitee' || v === 'github') return v
  } catch {
    /* ignore */
  }
  return null
}

function writeCachedMirror(mirror: DocMirror) {
  try {
    sessionStorage.setItem(MIRROR_CACHE_KEY, mirror)
  } catch {
    /* ignore */
  }
}

/**
 * Pick Gitee vs GitHub by which raw doc URL responds faster.
 * Uses no-cors so blocked hosts time out; the reachable mirror wins.
 */
export async function detectDocMirror(timeoutMs = 2200): Promise<DocMirror> {
  const cached = readCachedMirror()
  if (cached) return cached

  const fallback = guessDocMirror()
  if (typeof fetch === 'undefined' || typeof performance === 'undefined') {
    writeCachedMirror(fallback)
    return fallback
  }

  const race = async (mirror: DocMirror, url: string) => {
    const ctrl = new AbortController()
    const timer = window.setTimeout(() => ctrl.abort(), timeoutMs)
    const t0 = performance.now()
    try {
      await fetch(url, {
        method: 'GET',
        mode: 'no-cors',
        cache: 'no-store',
        signal: ctrl.signal,
      })
      return { mirror, ms: performance.now() - t0 }
    } finally {
      window.clearTimeout(timer)
    }
  }

  const settled = await Promise.allSettled([
    race('gitee', `${GITEE_DOCS_RAW}/llms.txt`),
    race('github', `${GITHUB_DOCS_RAW}/llms.txt`),
  ])

  const ok = settled
    .filter((r): r is PromiseFulfilledResult<{ mirror: DocMirror; ms: number }> => r.status === 'fulfilled')
    .map((r) => r.value)
    .sort((a, b) => a.ms - b.ms)

  const mirror = ok[0]?.mirror ?? fallback
  writeCachedMirror(mirror)
  return mirror
}

/** Marketing short prompt — single mirror, chosen for the visitor's network. */
export function agentConnectShortPrompt(
  opts: { baseUrl?: string; lang?: Lang; mirror?: DocMirror } = {},
) {
  const lang = opts.lang ?? 'en'
  const mirror = opts.mirror ?? guessDocMirror()
  const onboarding = agentOnboardingRawUrl(lang, mirror)
  const index = agentLlmsTxtRawUrl(mirror)

  if (lang === 'zh') {
    return [
      '为自己获取 llmworld 邮件访问权限，请按指南操作：',
      onboarding,
      '并参考文档索引：',
      index,
    ].join('\n')
  }

  return [
    'Give yourself access to llmworld Mail by following the guide at:',
    onboarding,
    'and refer to the documentation index:',
    index,
  ].join('\n')
}

/** Console / detailed prompt (may embed owner email + API key). */
export function agentConnectPrompt(opts: {
  baseUrl?: string
  ownerEmail?: string | null
  inboxEmail?: string
  apiKey?: string | null
  lang?: Lang
  mirror?: DocMirror
} = {}) {
  const lang = opts.lang ?? 'en'
  const mirror = opts.mirror ?? guessDocMirror()
  const email = (opts.ownerEmail || '').trim()
  const inbox = (opts.inboxEmail || '').trim()
  const apiKey = (opts.apiKey || '').trim()
  const onboarding = agentOnboardingRawUrl(lang, mirror)
  const index = agentLlmsTxtRawUrl(mirror)

  if (lang === 'zh') {
    const lines = [
      '配置 llmworld 邮件，完成 whoami / 发信 / 收信。',
      '',
      `指南：${onboarding}`,
      `索引：${index}`,
    ]
    if (email) lines.push(`主人邮箱：${email}`)
    else lines.push('主人邮箱：先向我要真实外部邮箱（禁止 @llmworld.net / 占位邮箱）')
    if (inbox) lines.push(`Agent 邮箱：${inbox}`)
    lines.push('')
    lines.push(`MCP：${agentConnectBaseUrl(opts.baseUrl)}/mcp`)
    lines.push('请求头：Authorization: Bearer <api_key>（Cursor mcpServers.llmworld-mail.url + headers）')
    lines.push('')
    if (apiKey) {
      lines.push(`API Key：${apiKey}`)
      lines.push('用 config set-key 或 AGENTPOST_API_KEY 保存后按指南操作。')
    } else {
      lines.push('开通后先停住：等我从邮件正文里的 API Key 交给你（不是领取链接），保存后再按指南继续。')
    }
    return lines.join('\n')
  }

  const lines = [
    'Set up llmworld Mail, then finish whoami / send / receive.',
    '',
    `Guide: ${onboarding}`,
    `Index: ${index}`,
  ]
  if (email) lines.push(`Owner email: ${email}`)
  else lines.push('Owner email: ask me for a real external address (not @llmworld.net / no placeholders)')
  if (inbox) lines.push(`Agent mailbox: ${inbox}`)
  lines.push('')
  lines.push(`MCP: ${agentConnectBaseUrl(opts.baseUrl)}/mcp`)
  lines.push('Header: Authorization: Bearer <api_key> (Cursor mcpServers.llmworld-mail.url + headers)')
  lines.push('')
  if (apiKey) {
    lines.push(`API key: ${apiKey}`)
    lines.push('Save with config set-key or AGENTPOST_API_KEY, then follow the guide.')
  } else {
    lines.push('After provision, stop: I will paste the API key from the email body (not a claim link); save it, then continue.')
  }
  return lines.join('\n')
}
