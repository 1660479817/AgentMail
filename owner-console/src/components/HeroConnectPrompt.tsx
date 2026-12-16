import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from 'react'
import { Link } from 'react-router-dom'
import { Copy } from 'lucide-react'
import {
  agentConnectShortPrompt,
  agentLlmsTxtRawUrl,
  agentOnboardingRawUrl,
  detectDocMirror,
  guessDocMirror,
  type DocMirror,
} from '@/components/agentConnect'
import brandMarkBlack from '@/assets/brand-mark-black.png'
import { AgentFamiliarOnFlap } from '@/marketing/AgentFamiliarStrip'
import type { Lang } from '@/marketing/i18n'
import { copy as marketingCopy } from '@/marketing/i18n'
import { cn } from '@/lib/utils'

/** Stable public URLs so index.html can preload the LCP card without hashed asset names. */
const cardImg = '/hero-mail/card.webp?v=cream2'
const lidImg = '/hero-mail/lid.webp?v=cream2'
const flapImg = '/hero-mail/flap.webp?v=cream2'

const ANIM_MS = 1000
const FLAP_EASE = 'cubic-bezier(0.37, 0, 0.63, 1)'
const ROOM_RATIO = 176 / 1092
/** Front/back flap plate height — must stay clear of the CTAs once rotateX opens */
const FLAP_RATIO = 228 / 1092

const BACK_LID_PATH =
  'M1080 0L1063 158C1061.5 168 1054 175 1043 175H41C30 175 22.5 168 21 158L4 0'
const FRONT_FLAP_PATH =
  'M18 0H1066C1075 0 1081 6 1080 15L1063 158C1061.5 168 1054 175 1043 175H41C30 175 22.5 168 21 158L4 15C3 6 9 0 18 0Z'

function svgMask(path: string): CSSProperties {
  const url = `url("data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1092 228' preserveAspectRatio='none'><path d='${path}'/></svg>`,
  )}")`
  return {
    maskImage: url,
    maskSize: '100% 100%',
    WebkitMaskImage: url,
    WebkitMaskSize: '100% 100%',
  }
}

const backLidMask = svgMask(`${BACK_LID_PATH}Z`)
const frontFlapMask = svgMask(FRONT_FLAP_PATH)

type SpringState = {
  target: number
  from: number
  velocity: number
  since: number
  frame: number
}

function springStep(state: SpringState, now: number): [number, number] {
  const t = Math.max(0, now - state.since) / 1000
  const B = state.from - state.target
  const r = state.velocity + 5.5 * B
  const a = Math.exp(-5.5 * t)
  return [state.target + (B + r * t) * a, (r - 5.5 * (B + r * t)) * a]
}

function scrubProgress(
  state: SpringState,
  target: number,
  onFrame: (v: number) => void,
  opts: { start?: () => void; rest?: () => void } = {},
) {
  if (state.target === target) return
  const now = performance.now()
  const [from, velocity] = state.frame ? springStep(state, now) : [state.target, 0]
  Object.assign(state, { target, from, velocity, since: now })

  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    if (state.frame) opts.rest?.()
    cancelAnimationFrame(state.frame)
    state.frame = 0
    onFrame(target)
    return
  }

  const tick = (t: number) => {
    const [pos, vel] = springStep(state, t)
    if (Math.abs(pos - state.target) < 5e-4 && Math.abs(vel) < 0.005) {
      onFrame(state.target)
      state.frame = 0
      opts.rest?.()
      return
    }
    onFrame(pos)
    state.frame = requestAnimationFrame(tick)
  }

  if (!state.frame) {
    opts.start?.()
    state.frame = requestAnimationFrame(tick)
  }
}

function keyframes(
  prop: string,
  from: string | number,
  to: string | number,
  start: number,
  end: number,
  easing = 'linear',
) {
  return [
    { [prop]: from, offset: 0 },
    { [prop]: from, offset: start, easing },
    { [prop]: to, offset: end },
    { [prop]: to, offset: 1 },
  ]
}

function clamp01(v: number, a: number, b: number) {
  return Math.min(1, Math.max(0, (v - a) / (b - a)))
}

/**
 * Hero mail stage — WAAPI scrub + spring progress.
 * Closed: address line outside. Hover / click: flap opens, onboarding letter rises.
 */
export function HeroConnectPrompt({
  lang,
  baseUrl,
}: {
  lang: Lang
  baseUrl?: string
  open?: boolean
  onToggle?: () => void
}) {
  const t = marketingCopy[lang]
  const reactId = useId().replace(/:/g, '')
  const paperId = `hero-paper-${reactId}`

  const groupRef = useRef<HTMLDivElement>(null)
  const toggleRef = useRef<HTMLButtonElement>(null)
  const animsRef = useRef<Animation[]>([])
  const springRef = useRef<SpringState>({
    target: 0,
    from: 0,
    velocity: 0,
    since: 0,
    frame: 0,
  })
  const progressRef = useRef(0)
  const metricsRef = useRef<{ width: number; height: number; peekRise: number } | null>(
    null,
  )

  const [hovering, setHovering] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [copied, setCopied] = useState(false)
  const [finePointer, setFinePointer] = useState(true)
  const [mirror, setMirror] = useState<DocMirror>(() => guessDocMirror())

  useEffect(() => {
    let cancelled = false
    void detectDocMirror().then((m) => {
      if (!cancelled) setMirror(m)
    })
    return () => {
      cancelled = true
    }
  }, [])

  const prompt = useMemo(
    () => agentConnectShortPrompt({ baseUrl, lang, mirror }),
    [baseUrl, lang, mirror],
  )
  const onboarding = agentOnboardingRawUrl(lang, mirror)
  const index = agentLlmsTxtRawUrl(mirror)

  // Hover / click opens the letter with the agent onboarding prompt.
  const open = expanded || hovering
  const progressTarget = open ? 1 : 0

  useEffect(() => {
    const mq = window.matchMedia('(hover: hover) and (pointer: fine)')
    const sync = () => setFinePointer(mq.matches)
    sync()
    mq.addEventListener('change', sync)
    return () => mq.removeEventListener('change', sync)
  }, [])

  useEffect(() => {
    if (!expanded) return
    function onPointerDown(e: PointerEvent) {
      const root = groupRef.current
      if (!root) return
      if (root.contains(e.target as Node)) return
      if ((e.target as HTMLElement | null)?.closest?.('[data-hero-connect-cta]')) return
      setExpanded(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.key !== 'Escape') return
      if (groupRef.current?.contains(document.activeElement)) {
        toggleRef.current?.focus()
      }
      setExpanded(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [expanded])

  useEffect(() => {
    return () => {
      cancelAnimationFrame(springRef.current.frame)
      for (const a of animsRef.current) a.cancel()
    }
  }, [])

  // Build / rebuild WAAPI tracks (agentmail useLayoutEffect + ResizeObserver)
  useLayoutEffect(() => {
    const root = groupRef.current
    if (!root) return

    const q = (name: string) => [...root.querySelectorAll<HTMLElement>(`[data-${name}]`)]
    const [room] = q('room')
    const [paper] = q('paper')
    const [peek] = q('peek')
    if (!room || !paper || !peek) return

    const rebuild = () => {
      const width = root.offsetWidth
      const height = paper.offsetHeight
      const peekRise = peek.offsetTop + peek.offsetHeight
      const prev = metricsRef.current
      if (
        prev &&
        prev.width === width &&
        prev.height === height &&
        prev.peekRise === peekRise
      ) {
        return
      }
      metricsRef.current = { width, height, peekRise }

      // Keep closed hero compact (no empty lid well). Grow clearance only as the flap opens
      // so CTAs stay clear and the agent logo strip stays near the first viewport.
      const lidClear = width * FLAP_RATIO
      const paperWell = Math.max(0, width * ROOM_RATIO - 83 + 32)
      const fullRise = height - 10
      const riseAt = (p: number) =>
        p < 0.55
          ? peekRise * clamp01(p, 0.3, 0.55)
          : peekRise + (fullRise - peekRise) * clamp01(p, 0.55, 1)
      const roomAt = (p: number) =>
        lidClear * clamp01(p, 0.05, 0.5) +
        paperWell * clamp01(p, 0.2, 0.55) +
        Math.max(0, riseAt(p) - peekRise)

      for (const a of animsRef.current) a.cancel()
      const timing: KeyframeAnimationOptions = {
        duration: ANIM_MS,
        fill: 'both',
      }

      const seals = q('seal').map((el) =>
        el.animate(keyframes('opacity', 0, 1, 0, 0.12), timing),
      )
      const flaps = q('flap').map((el) =>
        el.animate(
          keyframes('transform', 'rotateX(0deg)', 'rotateX(180deg)', 0.06, 0.5, FLAP_EASE),
          timing,
        ),
      )
      const lips = q('lip').map((el) =>
        el.animate(keyframes('opacity', 0, 1, 0.3, 0.42), timing),
      )
      const paperAnim = paper.animate(
        [0, 0.3, 0.55, 1].map((offset) => ({
          transform: `translateY(${height - riseAt(offset)}px)`,
          offset,
        })),
        timing,
      )
      const roomAnim = room.animate(
        Array.from({ length: 49 }, (_, i) => {
          const p = i / 48
          return {
            height: `${roomAt(p)}px`,
            offset: p,
          }
        }),
        timing,
      )

      animsRef.current = [...seals, ...flaps, ...lips, paperAnim, roomAnim]
      for (const a of animsRef.current) a.pause()
      const t = ANIM_MS * Math.min(1, Math.max(0, progressRef.current))
      for (const a of animsRef.current) a.currentTime = t
      root.dataset.closed = String(progressRef.current < 5e-4)
    }

    rebuild()
    const ro = new ResizeObserver(rebuild)
    ro.observe(root)
    ro.observe(paper)
    ro.observe(peek)
    return () => {
      ro.disconnect()
      cancelAnimationFrame(springRef.current.frame)
      springRef.current.frame = 0
      for (const a of animsRef.current) a.cancel()
      animsRef.current = []
      metricsRef.current = null
    }
  }, [])

  useEffect(() => {
    scrubProgress(springRef.current, progressTarget, (v) => {
      progressRef.current = v
      const t = ANIM_MS * Math.min(1, Math.max(0, v))
      for (const a of animsRef.current) a.currentTime = t
      if (groupRef.current) {
        groupRef.current.dataset.closed = String(v < 5e-4)
      }
    })
  }, [progressTarget])

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      /* ignore */
    }
  }

  // Closed: no reserved well (logos stay near the envelope). Open: WAAPI grows room.
  const roomStyle = { height: 0 } as const

  return (
    <div className="mt-8 flex w-full flex-col items-center">
      <div className="relative z-20 mb-5 flex flex-wrap items-center justify-center gap-3">
        <Link
          to="/login"
          className="inline-flex h-11 items-center rounded-full bg-white px-5 text-[14px] font-semibold text-[#14181F] transition-opacity hover:opacity-90"
        >
          {t.hero.connect}
        </Link>
        <a
          href="#how-it-works"
          className="inline-flex h-11 items-center rounded-full border border-white/22 px-5 text-[14px] font-medium text-white/80 transition-colors hover:bg-white/[0.06]"
        >
          {t.hero.howItWorks}
        </a>
      </div>

      <div
        ref={groupRef}
        className="group/hero relative z-10 w-full max-w-[545.77px] [container-type:inline-size]"
        data-closed="true"
        onPointerEnter={(e) => {
          if (finePointer && e.pointerType === 'mouse') setHovering(true)
        }}
        onPointerLeave={() => setHovering(false)}
      >
        <div data-room aria-hidden style={roomStyle} />

        <div className="relative overflow-x-clip [overflow-clip-margin:8px]">
          {/* z-0: back lid (open face) */}
          <span
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 z-0 aspect-[1092/228] w-full [perspective-origin:50%_0] [perspective:900px] group-data-[closed=true]/hero:invisible"
          >
            <span data-flap className="absolute inset-0 origin-top [transform-style:preserve-3d]">
              <span
                style={backLidMask}
                className="absolute inset-0 [backface-visibility:hidden] [transform:rotateX(180deg)_scaleY(-1)]"
              >
                <img
                  src={lidImg}
                  alt=""
                  className="absolute inset-0 size-full max-w-none object-cover"
                  draggable={false}
                />
                <span className="absolute inset-0 bg-gradient-to-b from-[#F0EEE9]/20 to-transparent" />
                {/* no edge stroke — avoids a dark “印子” under the CTA when peeking */}
              </span>
            </span>
          </span>

          <img
            data-card
            src={cardImg}
            alt=""
            className="relative z-20 h-auto w-full"
            draggable={false}
          />

          {/* Center brand seal on face body */}
          <img
            aria-hidden
            src={brandMarkBlack}
            alt=""
            className="pointer-events-none absolute z-[25] left-1/2 top-[48%] w-[12%] -translate-x-1/2 -translate-y-1/2 select-none"
            draggable={false}
          />

          <span
            aria-hidden
            className={cn(
              'pointer-events-none absolute z-[25] right-[3.8%] bottom-[23.6%]',
              'max-w-[58%] text-right font-mono leading-[1.15] tracking-[0.04em]',
              'text-[#2f4f66]/88',
              lang === 'en' ? 'text-[1.95cqw] uppercase' : 'text-[1.75cqw] tracking-[0.02em]',
            )}
          >
            {t.hero.cardStamp}
          </span>

          {/* z-30: lid spacer + lip shade (data-seal drives height flash timing) */}
          <span
            aria-hidden
            className="pointer-events-none absolute inset-x-0 top-0 z-30 group-data-[closed=true]/hero:invisible"
          >
            <img
              data-seal
              src={lidImg}
              alt=""
              className="h-auto w-full opacity-0"
              draggable={false}
            />
            <span
              data-lip
              className="absolute top-0 right-[1.1%] left-[0.37%] h-[2.2cqw] rounded-t-[1.1cqw] bg-gradient-to-b from-black/12 to-transparent opacity-0"
            />
          </span>

          {/*
            z-40: front flap — stays mounted when closed so the address rides the lid.
            Text lives on the front face and rotates with data-flap (backface-hidden).
          */}
          <span
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 z-40 aspect-[1092/228] w-full [perspective-origin:50%_0] [perspective:900px]"
          >
            <span data-flap className="absolute inset-0 origin-top [transform-style:preserve-3d]">
              <span
                style={frontFlapMask}
                className="absolute inset-0 overflow-hidden [backface-visibility:hidden]"
              >
                <img
                  src={cardImg}
                  alt=""
                  className="absolute top-0 left-0 h-auto w-full max-w-none"
                  draggable={false}
                />
                <img
                  data-seal
                  src={flapImg}
                  alt=""
                  className="absolute inset-0 size-full max-w-none opacity-0"
                  draggable={false}
                />
                <span
                  className={cn(
                    'absolute left-[5.5%] top-[22%]',
                    'max-w-[42%] font-mono leading-[1.25] tracking-[0.06em]',
                    'text-[#1a2330]/88',
                    lang === 'en' ? 'text-[2.05cqw] uppercase' : 'text-[2.35cqw]',
                  )}
                >
                  {t.hero.letterAddress}
                </span>
                <AgentFamiliarOnFlap />
              </span>
            </span>
          </span>

          <button
            ref={toggleRef}
            type="button"
            className="absolute top-0 right-[1.1%] bottom-[20.7%] left-[0.37%] z-50 cursor-pointer rounded-[1.1cqw] border-0 bg-transparent outline-none focus-visible:ring-2 focus-visible:ring-white/70"
            aria-label={t.hero.promptToggle}
            aria-expanded={open}
            aria-controls={paperId}
            onClick={() => setExpanded((v) => !v)}
          />

          {/* letter well */}
          <div className="pointer-events-none absolute inset-x-0 bottom-full z-10 h-[800px] overflow-hidden">
            <div
              id={paperId}
              data-paper
              className={cn(
                'pointer-events-auto absolute right-[6.2%] bottom-0 left-[6.2%]',
                '[transform:translateY(100%)] rounded-t-[4px] bg-[#F0EEE9] text-[#111010]',
                /* 左右上角都斜切，贴合开口两侧斜边，避免折口露尖 */
                '[mask-image:linear-gradient(135deg,transparent_16px,#000_17px),linear-gradient(225deg,transparent_16px,#000_17px)]',
                '[-webkit-mask-image:linear-gradient(135deg,transparent_16px,#000_17px),linear-gradient(225deg,transparent_16px,#000_17px)]',
                '[mask-composite:intersect] [-webkit-mask-composite:source-in]',
                !open && 'cursor-pointer',
              )}
              onClick={(e) => {
                if (open) return
                if ((e.target as HTMLElement).closest('a')) return
                setExpanded(true)
              }}
              aria-hidden={!open && progressTarget < 0.5}
            >
              {/* data-peek: rise metric for WAAPI */}
              <div
                data-peek
                className="flex items-center justify-end gap-3 pt-2 pr-5 pb-1.5 pl-4"
              >
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#7EB6FF]" />
              </div>

              <div inert={!open ? true : undefined} className="border-t border-black/10 px-2 pt-1 pb-3">
                <div className="cursor-pointer rounded-md px-2 pt-0.5 pb-3 transition-colors duration-150 hover:bg-black/[0.03]">
                  <div className="flex items-center justify-between">
                    <p className="font-mono text-[11px] tracking-[0.02em] text-black/50">
                      {copied ? t.hero.copied : t.hero.promptLabel}
                    </p>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        void copy()
                      }}
                      className="flex size-8 cursor-pointer items-center justify-center rounded-md text-black/55 transition-colors hover:bg-black/8 hover:text-black"
                      aria-label={t.hero.copyPrompt}
                    >
                      <Copy className="h-3.5 w-3.5" />
                      <span className="sr-only">
                        {copied ? t.hero.copied : t.hero.copyPrompt}
                      </span>
                    </button>
                  </div>

                  {lang === 'zh' ? (
                    <div className="mt-1 flex flex-col gap-1 font-mono text-[13px] leading-[1.25] tracking-[-0.01em] text-black/80">
                      <p className="whitespace-pre-wrap">
                        为自己获取 llmworld 邮件访问权限，请按指南操作：
                      </p>
                      <a
                        href={onboarding}
                        target="_blank"
                        rel="noreferrer"
                        className="whitespace-pre-wrap break-all text-[#1A73E8] underline decoration-[#1A73E8]/40 underline-offset-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {onboarding}
                      </a>
                      <p className="whitespace-pre-wrap">并参考文档索引：</p>
                      <a
                        href={index}
                        target="_blank"
                        rel="noreferrer"
                        className="whitespace-pre-wrap break-all text-[#1A73E8] underline decoration-[#1A73E8]/40 underline-offset-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {index}
                      </a>
                    </div>
                  ) : (
                    <div className="mt-1 flex flex-col gap-1 font-mono text-[13px] leading-[1.25] tracking-[-0.01em] lowercase text-black/80">
                      <p className="whitespace-pre-wrap">
                        Give yourself access to llmworld Mail by following the guide at:
                      </p>
                      <a
                        href={onboarding}
                        target="_blank"
                        rel="noreferrer"
                        className="whitespace-pre-wrap break-all text-[#1A73E8] underline decoration-[#1A73E8]/40 underline-offset-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {onboarding}
                      </a>
                      <p className="whitespace-pre-wrap">and refer to the documentation index:</p>
                      <a
                        href={index}
                        target="_blank"
                        rel="noreferrer"
                        className="whitespace-pre-wrap break-all text-[#1A73E8] underline decoration-[#1A73E8]/40 underline-offset-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {index}
                      </a>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
