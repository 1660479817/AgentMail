import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  localeFor,
  readStoredLang,
  storeLang,
  type Lang,
} from '@/i18n/storage'

type LangContextValue = {
  lang: Lang
  setLang: (next: Lang) => void
  locale: string
}

const LangContext = createContext<LangContextValue | null>(null)

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => readStoredLang())

  const setLang = useCallback((next: Lang) => {
    setLangState(next)
    storeLang(next)
  }, [])

  useEffect(() => {
    document.documentElement.lang = localeFor(lang)
  }, [lang])

  const value = useMemo(
    () => ({ lang, setLang, locale: localeFor(lang) }),
    [lang, setLang],
  )

  return <LangContext.Provider value={value}>{children}</LangContext.Provider>
}

export function useLang(): LangContextValue {
  const ctx = useContext(LangContext)
  if (!ctx) {
    throw new Error('useLang must be used within LangProvider')
  }
  return ctx
}
