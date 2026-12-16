import { BrandMark } from '@/components/BrandMark'
import { cn } from '@/lib/utils'

type BrandLogoProps = {
  className?: string
  tag?: string
  size?: 'sm' | 'md' | 'lg'
  /** 深色底用白色 mark+字；浅色底用黑色 mark+字 */
  tone?: 'light' | 'dark'
  /** 是否显示图形 mark，默认 true */
  showMark?: boolean
}

const markSize = {
  sm: 'h-12 w-12',
  md: 'h-14 w-14',
  lg: 'h-16 w-16',
} as const

/** mark + 字标 AGENTPOST；旁注 tag 可选。全站导航/页脚/登录/Docs/控制台共用。 */
export function BrandLogo({
  className,
  tag,
  size = 'md',
  tone = 'light',
  showMark = true,
}: BrandLogoProps) {
  const word =
    size === 'lg'
      ? 'text-[2rem] md:text-[2.25rem]'
      : size === 'sm'
        ? 'text-[20px]'
        : 'text-[24px]'
  const onDark = tone === 'dark'

  return (
    <div className={cn('inline-flex items-center gap-3', className)}>
      {showMark ? <BrandMark tone={tone} className={markSize[size]} /> : null}
      <span
        className={cn(
          'font-semibold uppercase tracking-[0.04em]',
          onDark ? 'text-white' : 'text-[#14181F]',
          word,
        )}
      >
        AGENTPOST
      </span>
      {tag ? (
        <span
          className={cn(
            'rounded px-1.5 py-0.5 text-[12px] font-medium',
            onDark
              ? 'bg-white/12 text-white/75'
              : 'bg-[#e5e7eb] text-[#6b7280]',
          )}
        >
          {tag}
        </span>
      ) : null}
    </div>
  )
}
