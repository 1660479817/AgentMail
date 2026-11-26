import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

type Props = {
  total: number
  limit: number
  offset: number
  onPrev: () => void
  onNext: () => void
  /** 默认关闭：全局搜索在顶栏，列表页不再重复搜索框 */
  q?: string
  onQ?: (v: string) => void
  placeholder?: string
  showSearch?: boolean
  children?: ReactNode
}

export function ListControls({
  q = '',
  onQ,
  total,
  limit,
  offset,
  onPrev,
  onNext,
  placeholder = '搜索…',
  showSearch = false,
  children,
}: Props) {
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + limit, total)
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      {showSearch && onQ ? (
        <Input
          className="max-w-xs"
          value={q}
          placeholder={placeholder}
          onChange={(e) => onQ(e.target.value)}
        />
      ) : null}
      {children}
      <div className="ml-auto flex items-center gap-2 text-xs text-[var(--color-muted-foreground)]">
        <span>
          {from}–{to} / {total}
        </span>
        <Button size="sm" variant="outline" disabled={offset <= 0} onClick={onPrev}>
          上一页
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={offset + limit >= total}
          onClick={onNext}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}
