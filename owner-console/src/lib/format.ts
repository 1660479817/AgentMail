const STATUS_LABELS: Record<string, string> = {
  active: '可用',
  exhausted: '已用尽',
  expired: '已过期',
  revoked: '已作废',
  disabled: '已禁用',
  pending: '待确认',
}

/** API 状态码 → 中文 */
export function statusLabel(status: string): string {
  return STATUS_LABELS[status] || status
}

/** ISO 时间 → 本地可读（Asia/Shanghai，含秒，偏运维） */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(d)
}

/** 相对时间：刚刚 / 今天 14:32 / 昨天 / N 天前 / 日期 */
export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso

  const now = Date.now()
  const diffSec = Math.round((now - d.getTime()) / 1000)
  if (diffSec < 60) return '刚刚'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`

  const fmtDay = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
  const fmtHm = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
  const today = fmtDay.format(new Date(now))
  const that = fmtDay.format(d)
  if (that === today) return `今天 ${fmtHm.format(d)}`

  const yest = fmtDay.format(new Date(now - 86400000))
  if (that === yest) return `昨天 ${fmtHm.format(d)}`

  const diffDay = Math.floor(diffSec / 86400)
  if (diffDay < 7) return `${diffDay} 天前`

  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(d)
}

/** ISO 时间 → 仅日期 */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(d)
}
