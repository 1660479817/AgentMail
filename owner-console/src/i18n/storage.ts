export type Lang = 'en' | 'zh'

/** Keep key for continuity with marketing/login preference. */
const STORAGE_KEY = 'llmworld-marketing-lang'

export function readStoredLang(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'zh' || v === 'en') return v
  } catch {
    /* ignore */
  }
  return 'en'
}

export function storeLang(lang: Lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    /* ignore */
  }
}

export function localeFor(lang: Lang): string {
  return lang === 'zh' ? 'zh-CN' : 'en'
}
