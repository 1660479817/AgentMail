import brandMarkBlack from '@/assets/brand-mark-black.png'
import brandMarkWhite from '@/assets/brand-mark-white.png'
import brandMarkBlackHd from '@/assets/brand-mark-black-hd.png'
import brandMarkWhiteHd from '@/assets/brand-mark-white-hd.png'
import { cn } from '@/lib/utils'

type BrandMarkProps = {
  className?: string
  title?: string
  /** dark=白标（深色底）；light=黑标（浅底/控制台） */
  tone?: 'light' | 'dark'
  /** 登录大图用高清资源；其余沿用官方原标 */
  hd?: boolean
}

/**
 * 品牌标：官方位图；登录大图可选 hd 资源。
 */
export function BrandMark({
  className,
  title = 'AgentPost',
  tone = 'light',
  hd = false,
}: BrandMarkProps) {
  const src = hd
    ? tone === 'dark'
      ? brandMarkWhiteHd
      : brandMarkBlackHd
    : tone === 'dark'
      ? brandMarkWhite
      : brandMarkBlack

  return (
    <img
      src={src}
      alt={title}
      className={cn('shrink-0 object-contain', className)}
      draggable={false}
    />
  )
}
