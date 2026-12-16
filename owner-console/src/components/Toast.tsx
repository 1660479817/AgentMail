import { useEffect, useState } from 'react'
import { Check, X } from 'lucide-react'
import { cn } from '@/lib/utils'

export type ToastKind = 'success' | 'error' | 'info'

type ToastItem = {
  id: number
  message: string
  kind: ToastKind
}

type ToastListener = (items: ToastItem[]) => void

let seq = 0
let items: ToastItem[] = []
const listeners = new Set<ToastListener>()
const timers = new Map<number, number>()

function emit() {
  for (const fn of listeners) fn(items)
}

function dismiss(id: number) {
  const t = timers.get(id)
  if (t) {
    window.clearTimeout(t)
    timers.delete(id)
  }
  items = items.filter((x) => x.id !== id)
  emit()
}

/** Floating toast — does not push page layout. Errors stay longer and announce as alerts. */
export function toast(message: string, kind: ToastKind = 'success', ms?: number) {
  const text = (message || '').trim()
  if (!text) return
  const duration = ms ?? (kind === 'error' ? 6000 : 2800)
  const id = ++seq
  items = [...items.filter((x) => x.message !== text || x.kind !== kind), { id, message: text, kind }]
  emit()
  timers.set(
    id,
    window.setTimeout(() => dismiss(id), duration),
  )
}

export function ToastHost() {
  const [list, setList] = useState<ToastItem[]>(items)

  useEffect(() => {
    listeners.add(setList)
    setList(items)
    return () => {
      listeners.delete(setList)
    }
  }, [])

  if (!list.length) return null

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-end gap-2 px-4 sm:inset-x-auto sm:right-4">
      {list.map((item) => (
        <div
          key={item.id}
          className={cn(
            'pointer-events-auto flex w-full max-w-[min(92vw,420px)] items-center gap-3 rounded-xl border bg-white px-4 py-3 shadow-2',
            item.kind === 'error'
              ? 'border-danger-bg'
              : item.kind === 'info'
                ? 'border-line'
                : 'border-success-bg',
          )}
          role={item.kind === 'error' ? 'alert' : 'status'}
        >
          <span
            className={cn(
              'flex h-6 w-6 shrink-0 items-center justify-center rounded-full',
              item.kind === 'error'
                ? 'bg-red-500 text-white'
                : item.kind === 'info'
                  ? 'bg-[#1f1f1f] text-white'
                  : 'bg-emerald-500 text-white',
            )}
          >
            {item.kind === 'error' ? (
              <X className="h-3.5 w-3.5" strokeWidth={2.5} />
            ) : (
              <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
            )}
          </span>
          <p className="min-w-0 flex-1 text-[14px] leading-snug text-[#1f1f1f]">{item.message}</p>
          <button
            type="button"
            className="shrink-0 rounded-md p-0.5 text-[#9ca3af] hover:bg-[#f3f4f6] hover:text-[#6b7280]"
            aria-label="Close"
            onClick={() => dismiss(item.id)}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  )
}
