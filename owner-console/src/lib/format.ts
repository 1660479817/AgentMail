import { consoleCopy } from '@/i18n/console'
import { localeFor, type Lang } from '@/i18n/storage'

/** API status → localized label */
export function statusLabel(status: string, lang: Lang = 'en'): string {
  return consoleCopy[lang].status[status] || status
}

function part(
  d: Date,
  locale: string,
  type: Intl.DateTimeFormatPartTypes,
  options: Intl.DateTimeFormatOptions,
): string {
  return (
    new Intl.DateTimeFormat(locale, options)
      .formatToParts(d)
      .find((p) => p.type === type)?.value ?? ''
  )
}

/** yyyy/MM/dd in the viewer's local timezone. */
function formatYmd(d: Date, locale: string): string {
  const options: Intl.DateTimeFormatOptions = {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }
  const y = part(d, locale, 'year', options)
  const m = part(d, locale, 'month', options)
  const day = part(d, locale, 'day', options)
  return `${y}/${m}/${day}`
}

/** en: "Nov 26, 2026". zh: "2026/11/26". Local timezone. */
function formatDateValue(d: Date, lang: Lang): string {
  if (lang === 'zh') return formatYmd(d, 'zh-CN')
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  }).format(d)
}

function formatClock(d: Date, lang: Lang, withSeconds: boolean): string {
  const options: Intl.DateTimeFormatOptions = {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    ...(withSeconds ? { second: '2-digit' as const } : {}),
  }
  const locale = localeFor(lang)
  const hh = part(d, locale, 'hour', options)
  const mm = part(d, locale, 'minute', options)
  if (!withSeconds) return `${hh}:${mm}`
  const ss = part(d, locale, 'second', options)
  return `${hh}:${mm}:${ss}`
}

function timeZoneShort(d: Date, lang: Lang): string {
  try {
    return part(d, localeFor(lang), 'timeZoneName', { timeZoneName: 'short' })
  } catch {
    return ''
  }
}

/**
 * ISO time → local date + 24h clock.
 * en: "Nov 26, 2026, 16:04:12". zh: "2026/11/26 16:04:12".
 */
export function formatDateTime(
  iso: string | null | undefined,
  lang: Lang = 'en',
): string {
  if (!iso) return consoleCopy[lang].common.emDash
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const date = formatDateValue(d, lang)
  const clock = formatClock(d, lang, true)
  return lang === 'zh' ? `${date} ${clock}` : `${date}, ${clock}`
}

/** Absolute local time plus short timezone, for title/tooltip. */
export function formatZonedTitle(
  iso: string | null | undefined,
  lang: Lang = 'en',
): string | undefined {
  if (!iso) return undefined
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return undefined
  const when = formatDateTime(iso, lang)
  const zone = timeZoneShort(d, lang)
  return zone ? `${when} (${zone})` : when
}

/** Relative time. Calendar day boundaries follow the viewer's local timezone. */
export function formatRelativeTime(
  iso: string | null | undefined,
  lang: Lang = 'en',
): string {
  const t = consoleCopy[lang]
  if (!iso) return t.common.emDash
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso

  const now = Date.now()
  const diffSec = Math.round((now - d.getTime()) / 1000)
  if (diffSec < 60) return t.relative.justNow
  if (diffSec < 3600) {
    return t.relative.minutesAgo.replace('{n}', String(Math.floor(diffSec / 60)))
  }

  const fmtDay = new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
  const today = fmtDay.format(new Date(now))
  const that = fmtDay.format(d)
  const hm = formatClock(d, lang, false)
  if (that === today) return t.relative.todayAt.replace('{t}', hm)

  const yest = fmtDay.format(new Date(now - 86400000))
  if (that === yest) return t.relative.yesterdayAt.replace('{t}', hm)

  const diffDay = Math.floor(diffSec / 86400)
  if (diffDay < 7) {
    return t.relative.daysAgo.replace('{n}', String(diffDay))
  }

  return lang === 'zh'
    ? `${formatDateValue(d, lang)} ${hm}`
    : `${formatDateValue(d, lang)}, ${hm}`
}

/** ISO time → date only, in the viewer's local timezone. */
export function formatDate(
  iso: string | null | undefined,
  lang: Lang = 'en',
): string {
  if (!iso) return consoleCopy[lang].common.emDash
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return formatDateValue(d, lang)
}
