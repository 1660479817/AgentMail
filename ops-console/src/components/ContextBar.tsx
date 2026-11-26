import { Link } from 'react-router-dom'

type Crumb = { label: string; to?: string }

export function ContextBar({ crumbs, onClear }: { crumbs: Crumb[]; onClear?: () => void }) {
  if (crumbs.length === 0) return null
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 text-sm text-[var(--color-muted-foreground)]">
      {crumbs.map((c, i) => (
        <span key={`${c.label}-${i}`} className="inline-flex items-center gap-2">
          {i > 0 ? <span>/</span> : null}
          {c.to ? (
            <Link to={c.to} className="text-[var(--color-primary)] hover:underline">
              {c.label}
            </Link>
          ) : (
            <span className="text-[var(--color-foreground)]">{c.label}</span>
          )}
        </span>
      ))}
      {onClear ? (
        <button
          type="button"
          className="ml-2 text-xs text-[var(--color-primary)] hover:underline"
          onClick={onClear}
        >
          查看全部
        </button>
      ) : null}
    </div>
  )
}
