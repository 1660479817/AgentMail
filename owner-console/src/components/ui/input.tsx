import * as React from 'react'
import { cn } from '@/lib/utils'

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, type, ...props }, ref) => (
  <input
    type={type}
    className={cn(
      'flex h-9 w-full rounded-md border border-line-strong bg-white px-3 py-1 text-sm text-text-1 transition-[border-color,box-shadow] duration-150 placeholder:text-text-4 focus-visible:border-action focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-action/15 disabled:cursor-not-allowed disabled:bg-paper-100 disabled:text-text-disabled',
      className,
    )}
    ref={ref}
    {...props}
  />
))
Input.displayName = 'Input'
