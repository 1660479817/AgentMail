import { cn } from '@/lib/utils'

/** Logo：实心信封 + 纸飞机，透明底。说明见 LOGO-BRIEF.md */
export function BrandMark({ className, size = 28 }: { className?: string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn('shrink-0', className)}
      aria-hidden
    >
      {/* 实心信封 */}
      <rect x="8" y="18" width="48" height="34" rx="3.5" fill="#1A73E8" />
      <path
        d="M8 21.5 32 36.5 56 21.5V21c0-1.66-1.34-3-3-3H11c-1.66 0-3 1.34-3 3v.5Z"
        fill="#1557B0"
      />
      <path
        d="M8 21.5 32 36.5 56 21.5"
        stroke="#E8F1FC"
        strokeWidth="1.4"
        strokeLinejoin="round"
        opacity="0.55"
      />
      {/* 前景纸飞机 */}
      <path
        d="M14.5 38.2 48.8 18.6c1.15-.66 2.4.42 1.9 1.64L40.2 48.1c-.35.86-1.55.9-1.96.07l-5.35-10.7-11.05 3.2c-.98.28-1.8-.74-1.34-1.67Z"
        fill="#FFFFFF"
      />
      <path d="M32.9 37.47 47.2 20.9 27.55 41.05l5.35-3.58Z" fill="#D6E4F7" />
    </svg>
  )
}

type BrandLogoProps = {
  className?: string
  markSize?: number
  tag?: string
  size?: 'sm' | 'md' | 'lg'
  /** 深色底（如登录地球区）用浅色字标 */
  tone?: 'light' | 'dark'
  /** 是否显示图形 mark；登录页可关，只留字标 */
  showMark?: boolean
}

export function BrandLogo({
  className,
  markSize,
  tag = '控制台',
  size = 'md',
  tone = 'light',
  showMark = true,
}: BrandLogoProps) {
  const mark =
    markSize ?? (size === 'lg' ? 40 : size === 'sm' ? 24 : 28)
  const word =
    size === 'lg'
      ? 'text-[1.75rem] md:text-[2rem]'
      : size === 'sm'
        ? 'text-[15px]'
        : 'text-[17px]'
  const onDark = tone === 'dark'

  return (
    <div className={cn('inline-flex items-center gap-2.5', className)}>
      {showMark ? <BrandMark size={mark} /> : null}
      <span
        className={cn(
          'font-semibold tracking-tight',
          onDark ? 'text-white' : 'text-[var(--color-primary)]',
          word,
        )}
      >
        llmworld
      </span>
      {tag ? (
        <span
          className={cn(
            'rounded px-1.5 py-0.5 text-[10px] font-medium',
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
