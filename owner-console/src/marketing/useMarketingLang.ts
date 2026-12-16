import { useEffect } from 'react'
import { useLang } from '@/i18n/lang'
import { copy, type Lang } from './i18n'

const PAGE_TITLE: Record<Lang, string> = {
  en: 'AgentPost — A dedicated inbox for your AI assistant',
  zh: 'AgentPost — 给你的 AI 助手一个专属邮箱',
}

/** Marketing / login pages: shared lang + marketing copy + document meta. */
export function useMarketingLang() {
  const { lang, setLang } = useLang()

  useEffect(() => {
    document.title = PAGE_TITLE[lang]
    const desc = document.querySelector('meta[name="description"]')
    if (desc) {
      desc.setAttribute(
        'content',
        lang === 'zh'
          ? '给你的 AI 助手一个专属 @llmworld.net 邮箱：不是帮你管邮箱，是给 AI 配上自己的邮箱。邮箱验证码登录。'
          : "A dedicated @llmworld.net inbox for your AI assistant. We're not AI for your email — we're email for your AI. Sign in with an email code.",
      )
    }
  }, [lang])

  return { lang, setLang, t: copy[lang] }
}
