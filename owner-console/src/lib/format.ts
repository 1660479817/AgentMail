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

/** ISO 时间 → 本地可读（Asia/Shanghai） */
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
