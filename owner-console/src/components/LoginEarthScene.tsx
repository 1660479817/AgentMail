import { useEffect, useRef, useState } from 'react'
import dotsMapUrl from '@/assets/login-dots-map.jpg'

/**
 * 地图与节点共用同一 2:1 画框，投影对齐，避免点漂到海岸线外。
 * 节点选内陆城市；保留长沙。
 */

type Hub = { x: number; y: number; name: string }
type Route = { id: string; d: string }

const LAT_MAX = 85
const LAT_MIN = -70

function project(lon: number, lat: number): { x: number; y: number } {
  return {
    x: ((lon + 180) / 360) * 800,
    y: ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * 400,
  }
}

/** 6 个内陆节点，保留长沙 */
const HUBS: Hub[] = [
  { ...project(-87.63, 41.88), name: 'chicago' },
  { ...project(-47.93, -15.78), name: 'brasilia' },
  { ...project(-3.7, 40.42), name: 'madrid' },
  { ...project(31.24, 30.04), name: 'cairo' },
  { ...project(77.21, 28.61), name: 'delhi' },
  { ...project(112.939, 28.228), name: 'changsha' },
]

function arcPath(a: Hub, b: Hub): string {
  const mx = (a.x + b.x) / 2
  const my = (a.y + b.y) / 2
  const dx = b.x - a.x
  const lift = Math.min(80, Math.abs(dx) * 0.22 + 20)
  return `M ${a.x} ${a.y} Q ${mx} ${my - lift} ${b.x} ${b.y}`
}

const by = (name: string) => HUBS.findIndex((h) => h.name === name)

const ROUTE_PAIRS: Array<[number, number]> = [
  [by('chicago'), by('madrid')],
  [by('chicago'), by('brasilia')],
  [by('madrid'), by('cairo')],
  [by('cairo'), by('delhi')],
  [by('delhi'), by('changsha')],
  [by('madrid'), by('changsha')],
]

const ROUTES: Route[] = ROUTE_PAIRS.filter(([i, j]) => i >= 0 && j >= 0).map(
  ([i, j], n) => ({
    id: `r${n}`,
    d: arcPath(HUBS[i], HUBS[j]),
  }),
)

const DRAW_MS = 2200
const HOLD_MS = 650
const FADE_MS = 450

export function LoginEarthScene() {
  const [ready, setReady] = useState(false)
  const [active, setActive] = useState(0)
  const [phase, setPhase] = useState<'draw' | 'hold' | 'fade'>('draw')
  const [dashOffset, setDashOffset] = useState(1)
  const [lineOpacity, setLineOpacity] = useState(1)
  const [flightId, setFlightId] = useState(0)

  useEffect(() => {
    const t = requestAnimationFrame(() => setReady(true))
    return () => cancelAnimationFrame(t)
  }, [])

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout>

    const tick = (routeIdx: number) => {
      if (cancelled) return
      setActive(routeIdx)
      setPhase('draw')
      setDashOffset(1)
      setLineOpacity(1)
      setFlightId((n) => n + 1)
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          if (!cancelled) setDashOffset(0)
        })
      })
      timer = setTimeout(() => {
        if (cancelled) return
        setPhase('hold')
        timer = setTimeout(() => {
          if (cancelled) return
          setPhase('fade')
          setLineOpacity(0)
          timer = setTimeout(() => {
            tick((routeIdx + 1) % ROUTES.length)
          }, FADE_MS)
        }, HOLD_MS)
      }, DRAW_MS)
    }

    tick(0)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [])

  const activeRoute = ROUTES[active]

  return (
    <div className="absolute inset-0 overflow-hidden bg-[#0d0d0d]">
      <style>{`
        @keyframes world-map-zoom {
          0% { transform: scale(1.03); }
          100% { transform: scale(1); }
        }
        .login-map-frame-idle { transform: scale(1.03); }
        .login-map-frame {
          animation: world-map-zoom 1.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
        }
        @media (prefers-reduced-motion: reduce) {
          .login-map-frame { animation: none; transform: none; }
        }
      `}</style>

      <div className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-55">
        {/* 同一 2:1 画框：图与 SVG 坐标严格对齐；整体压暗作氛围 */}
        <div
          className={`relative aspect-[2/1] h-[min(90vh,760px)] w-auto max-w-[96vw] ${
            ready ? 'login-map-frame' : 'login-map-frame-idle'
          }`}
        >
          <img
            src={dotsMapUrl}
            alt=""
            aria-hidden
            draggable={false}
            className="absolute inset-0 h-full w-full select-none object-fill"
            style={{
              opacity: 0.75,
              WebkitMaskImage:
                'radial-gradient(ellipse 78% 70% at 50% 48%, #000 35%, transparent 78%)',
              maskImage:
                'radial-gradient(ellipse 78% 70% at 50% 48%, #000 35%, transparent 78%)',
            }}
          />

          <svg
            viewBox="0 0 800 400"
            preserveAspectRatio="none"
            className="absolute inset-0 z-10 h-full w-full select-none"
            aria-hidden
          >
            <defs>
              <linearGradient id="login-map-line" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="white" stopOpacity="0" />
                <stop offset="5%" stopColor="#38bdf8" stopOpacity="1" />
                <stop offset="95%" stopColor="#38bdf8" stopOpacity="1" />
                <stop offset="100%" stopColor="white" stopOpacity="0" />
              </linearGradient>
            </defs>

            {activeRoute ? (
              <path
                key={`line-${activeRoute.id}-${flightId}`}
                d={activeRoute.d}
                pathLength={1}
                fill="none"
                stroke="url(#login-map-line)"
                strokeWidth="1.8"
                strokeOpacity="0.85"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={{
                  strokeDasharray: 1,
                  strokeDashoffset: dashOffset,
                  opacity: lineOpacity,
                  transition:
                    phase === 'draw'
                      ? `stroke-dashoffset ${DRAW_MS}ms linear`
                      : phase === 'fade'
                        ? `opacity ${FADE_MS}ms linear`
                        : 'none',
                }}
              />
            ) : null}

            {activeRoute && phase === 'draw' ? (
              <FlightEnvelope
                key={`flight-${flightId}`}
                path={activeRoute.d}
                durMs={DRAW_MS}
                flightId={flightId}
              />
            ) : null}

            {HUBS.map((h, i) => (
              <g key={h.name}>
                <circle cx={h.x} cy={h.y} r="2" fill="#38bdf8" opacity="0.5">
                  <animate
                    attributeName="r"
                    from="2"
                    to="8"
                    dur="1.5s"
                    begin={`${(i * 0.13).toFixed(2)}s`}
                    repeatCount="indefinite"
                  />
                  <animate
                    attributeName="opacity"
                    from="0.5"
                    to="0"
                    dur="1.5s"
                    begin={`${(i * 0.13).toFixed(2)}s`}
                    repeatCount="indefinite"
                  />
                </circle>
                <circle cx={h.x} cy={h.y} r="2" fill="#38bdf8" />
              </g>
            ))}
          </svg>
        </div>
      </div>
    </div>
  )
}

/**
 * SMIL begin="0s" 相对文档时间：第二次重挂载时动画已结束，信封会冻在终点。
 * 必须 begin="indefinite" + beginElement() 每次开画。
 */
function FlightEnvelope({
  path,
  durMs,
  flightId,
}: {
  path: string
  durMs: number
  flightId: number
}) {
  const motionRef = useRef<SVGAnimateMotionElement | null>(null)

  useEffect(() => {
    const el = motionRef.current
    if (!el) return
    try {
      el.beginElement()
    } catch {
      /* older engines */
    }
  }, [flightId, path])

  return (
    <g opacity="0.92">
      <circle cx="0" cy="0" r="6" fill="#38bdf8" opacity="0.14" />
      <g transform="translate(-5 -3.5)">
        <rect
          x="0.4"
          y="0.7"
          width="9.2"
          height="6.4"
          rx="0.9"
          fill="rgba(224,242,254,0.9)"
          stroke="#38bdf8"
          strokeWidth="0.85"
        />
        <path
          d="M0.7 1.1 5 4.4 9.3 1.1"
          fill="none"
          stroke="#38bdf8"
          strokeWidth="0.85"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      </g>
      <animateMotion
        ref={motionRef}
        dur={`${durMs}ms`}
        begin="indefinite"
        fill="freeze"
        rotate="auto"
        path={path}
      />
    </g>
  )
}
