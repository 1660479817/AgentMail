/** Key scope → 中文 */
export function scopeLabel(scope: string | undefined, row?: { inbox_id?: string | null; pod_id?: string | null }): string {
  const s =
    scope ||
    (row?.inbox_id ? 'inbox' : row?.pod_id ? 'pod' : 'org')
  if (s === 'inbox') return '邮箱级'
  if (s === 'pod') return '工作区级'
  return '账号级'
}

export function scopeOf(row: {
  scope?: string
  inbox_id?: string | null
  pod_id?: string | null
}): 'org' | 'pod' | 'inbox' {
  if (row.scope === 'org' || row.scope === 'pod' || row.scope === 'inbox') return row.scope
  if (row.inbox_id) return 'inbox'
  if (row.pod_id) return 'pod'
  return 'org'
}
