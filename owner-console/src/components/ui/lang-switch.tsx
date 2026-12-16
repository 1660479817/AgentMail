import { cn } from '@/lib/utils'
import type { Lang } from '@/i18n/storage'

/** The only language switch: 28px capsule, aria-pressed, ink when selected. */
export function LangSwitch({
  lang,
  onChange,
  ariaLabel = 'Language',
  labels,
  className,
}: {
  lang: Lang
  onChange: (next: Lang) => void
  ariaLabel?: string
  labels?: { en: string; zh: string }
  className?: string
}) {
  const en = labels?.en ?? 'EN'
  const zh = labels?.zh ?? '中文'
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={cn(
        'inline-flex h-7 items-center rounded-full border border-line-strong bg-white p-0.5 text-[12px] font-medium',
        className,
      )}
    >
      {(
        [
          ['en', en],
          ['zh', zh],
        ] as const
      ).map(([code, label]) => {
        const pressed = lang === code
        return (
          <button
            key={code}
            type="button"
            aria-pressed={pressed}
            onClick={() => onChange(code)}
            className={cn(
              'h-6 rounded-full px-2.5 transition-colors duration-150',
              pressed ? 'bg-action text-action-fg' : 'text-text-3 hover:text-text-1',
            )}
          >
            {label}
          </button>
        )
      })}
    </div>
  )
}
