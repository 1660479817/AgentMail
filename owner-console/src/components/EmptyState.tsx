import type { ReactNode } from 'react'
import { useConsoleCopy } from '@/i18n/console'
import { cn } from '@/lib/utils'

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-3 rounded-2xl border border-[#e8eaed] bg-white px-6 py-16 text-center',
        className,
      )}
    >
      {icon ? (
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#f0f1f3] text-[#6b7280]">
          {icon}
        </div>
      ) : null}
      <div className="space-y-1">
        <p className="text-[16px] font-medium text-[#1f1f1f]">{title}</p>
        {description ? (
          <p className="max-w-sm text-sm leading-relaxed text-text-3">{description}</p>
        ) : null}
      </div>
      {action ? <div className="pt-1">{action}</div> : null}
    </div>
  )
}

export function PageSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-hidden>
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-2xl border border-[#e8eaed] bg-white p-5"
        >
          <div className="h-4 w-40 max-w-full rounded bg-[#eef0f3]" />
          <div className="mt-3 h-3 w-72 max-w-full rounded bg-[#f3f4f6]" />
          <div className="mt-2 h-3 w-52 max-w-full rounded bg-[#f3f4f6]" />
        </div>
      ))}
    </div>
  )
}

export function InlineError({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  const t = useConsoleCopy()
  return (
    <div className="rounded-xl border border-[#fecaca] bg-[#fef2f2] px-4 py-3 text-sm text-[#b91c1c]">
      <p>{message}</p>
      {onRetry ? (
        <button
          type="button"
          className="mt-2 text-sm font-medium underline underline-offset-2"
          onClick={onRetry}
        >
          {t.empty.retry}
        </button>
      ) : null}
    </div>
  )
}
