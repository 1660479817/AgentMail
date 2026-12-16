/**
 * Social-proof logo strip.
 * Industry marks (temporary until real customers land);
 * PerfXLab is the parent brand — https://perfxlab.cn/
 */
import alchemy from '@/assets/logos/alchemy.png'
import clay from '@/assets/logos/clay.svg'
import eve from '@/assets/logos/eve.svg'
import factory from '@/assets/logos/factory.png'
import perfxlab from '@/assets/logos/perfxlab.png'
import polsia from '@/assets/logos/polsia.png'
import primeIntellect from '@/assets/logos/prime-intellect.png'
import replit from '@/assets/logos/replit.png'
import salient from '@/assets/logos/salient.png'

const MARKS: Array<{ name: string; label: string; src: string; height?: number }> = [
  { name: 'perfxlab', label: 'PerfXLab', src: perfxlab, height: 22 },
  { name: 'clay', label: 'Clay', src: clay, height: 22 },
  { name: 'replit', label: 'Replit', src: replit, height: 20 },
  { name: 'salient', label: 'Salient', src: salient, height: 20 },
  { name: 'eve', label: 'Eve', src: eve, height: 22 },
  { name: 'factory', label: 'Factory', src: factory, height: 18 },
  { name: 'alchemy', label: 'Alchemy', src: alchemy, height: 20 },
  { name: 'polsia', label: 'Polsia', src: polsia, height: 20 },
  { name: 'prime-intellect', label: 'Prime Intellect', src: primeIntellect, height: 18 },
]

/** 慢速横向滚动：持续有动效，但不抢 CTA。 */
export function PlaceholderLogos() {
  const row = (keyPrefix: string) => (
    <ul className="flex shrink-0 items-center gap-12 px-6 md:gap-16">
      {MARKS.map((m) => (
        <li key={`${keyPrefix}-${m.name}`} className="opacity-55 grayscale transition-opacity hover:opacity-80">
          <img
            src={m.src}
            alt={m.label}
            style={{ height: m.height ?? 20, width: 'auto' }}
            className="block max-w-[140px] object-contain object-left"
            loading="lazy"
            decoding="async"
          />
        </li>
      ))}
    </ul>
  )

  return (
    <div
      aria-hidden
      className="relative overflow-hidden"
      style={{
        WebkitMaskImage:
          'linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)',
        maskImage: 'linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)',
      }}
    >
      <style>{`
        @keyframes logo-marquee {
          from { transform: translateX(0); }
          to { transform: translateX(-50%); }
        }
        .logo-marquee-track {
          display: flex;
          width: max-content;
          animation: logo-marquee 48s linear infinite;
        }
        @media (prefers-reduced-motion: reduce) {
          .logo-marquee-track { animation: none; }
        }
      `}</style>
      <div className="logo-marquee-track">
        {row('a')}
        {row('b')}
      </div>
    </div>
  )
}
