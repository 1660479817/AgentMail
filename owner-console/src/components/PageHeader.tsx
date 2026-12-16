import type { ReactNode } from 'react'

/** Console page header: optional breadcrumb, H1 24/30, description 14/22, actions. */
export function PageHeader({
  title,
  description,
  breadcrumb,
  actions,
}: {
  title?: ReactNode
  description?: ReactNode
  breadcrumb?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {breadcrumb ? (
          <div className="mb-1 text-xs leading-4 text-text-3">{breadcrumb}</div>
        ) : null}
        {title ? (
          <h1 className="text-balance text-[24px] font-semibold leading-[30px] tracking-tight text-text-1">
            {title}
          </h1>
        ) : null}
        {description ? (
          <div
            className={
              title
                ? 'mt-1 max-w-3xl text-pretty text-sm leading-[22px] text-text-3'
                : 'max-w-3xl text-pretty text-sm leading-[22px] text-text-3'
            }
          >
            {description}
          </div>
        ) : null}
      </div>
      {actions ? (
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      ) : null}
    </header>
  )
}
