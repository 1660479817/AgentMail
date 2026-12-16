import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import {
  ArrowRight,
  Inbox,
  KeyRound,
  Lock,
  Menu,
  Radio,
  X,
} from 'lucide-react'
import { agentOnboardingUrl } from '@/components/agentConnect'
import { HeroConnectPrompt } from '@/components/HeroConnectPrompt'
import { BrandLogo } from '@/components/BrandLogo'
import { LoginEarthScene } from '@/components/LoginEarthScene'
import { PlaceholderLogos } from '@/marketing/PlaceholderLogos'
import { Reveal } from '@/marketing/Reveal'
import { UseCaseDemo } from '@/marketing/UseCaseDemo'
import { useMarketingLang } from '@/marketing/useMarketingLang'
import { useAuthStore } from '@/store/auth'
import { cn } from '@/lib/utils'

/** 对外联系；若需更换只改这里 */
const CONTACT_EMAIL = 'litongping@perfxlab.com'

const FEATURE_ICONS = [Inbox, Radio, Lock, KeyRound] as const

export function MarketingHomePage() {
  const { lang, setLang, t } = useMarketingLang()
  const token = useAuthStore((s) => s.token)
  const reduceMotion = useReducedMotion()
  const [mobileNav, setMobileNav] = useState(false)
  const [useCase, setUseCase] = useState(0)
  /** 鼠标在左侧卡片上：暂停轮播；移开后继续 */
  const [useCasePaused, setUseCasePaused] = useState(false)
  /** 点「怎么用」滚动时忽略 hover，避免页面上移误触下一项 */
  const ignoreUseCaseHoverRef = useRef(false)
  const [featureTab, setFeatureTab] = useState(0)
  const [scrolled, setScrolled] = useState(false)

  function selectUseCase(i: number) {
    if (ignoreUseCaseHoverRef.current) return
    setUseCase(i)
  }

  function goHowItWorks(e: MouseEvent<HTMLAnchorElement>) {
    e.preventDefault()
    ignoreUseCaseHoverRef.current = true
    setUseCasePaused(true)
    document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' })
    window.setTimeout(() => {
      ignoreUseCaseHoverRef.current = false
    }, 900)
  }

  const fadeSwap = reduceMotion
    ? undefined
    : {
        initial: { opacity: 0, y: 6 },
        animate: { opacity: 1, y: 0 },
        exit: { opacity: 0, y: -4 },
        transition: { duration: 0.22, ease: [0.16, 1, 0.3, 1] as const },
      }

  const docUrl = agentOnboardingUrl(undefined, lang)
  const useCaseCount = t.useCases.items.length

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 16)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    if (reduceMotion || useCasePaused || useCaseCount < 2) return
    const id = window.setInterval(() => {
      setUseCase((i) => (i + 1) % useCaseCount)
    }, 9000)
    return () => window.clearInterval(id)
  }, [reduceMotion, useCasePaused, useCaseCount])

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-[#0a0a0a] text-white">
      {/* 点阵地球 + 航线：原登录页氛围，固定在视口作背景 */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#0a0a0a]">
        <LoginEarthScene />
        {/* 左侧护住 Hero CTA；右侧/中部透出地图；底部压暗 */}
        <div
          aria-hidden
          className="absolute inset-0"
          style={{
            background:
              'linear-gradient(90deg, rgba(10,10,10,0.88) 0%, rgba(10,10,10,0.72) 22%, rgba(10,10,10,0.28) 42%, transparent 58%),' +
              'radial-gradient(ellipse 80% 70% at 62% 44%, transparent 0%, transparent 40%, rgba(10,10,10,0.3) 70%, rgba(10,10,10,0.7) 100%),' +
              'linear-gradient(180deg, rgba(10,10,10,0.2) 0%, transparent 26%, transparent 52%, rgba(10,10,10,0.5) 78%, #0a0a0a 100%)',
          }}
        />
      </div>

      <header
        className={cn(
          'fixed inset-x-0 top-0 z-30 border-b transition-[background-color,border-color,backdrop-filter] duration-300',
          scrolled
            ? 'border-white/[0.1] bg-[#0a0a0a]/82 backdrop-blur-md'
            : 'border-white/[0.06] bg-[#0a0a0a]/40 backdrop-blur-sm',
        )}
      >
        <div className="mx-auto flex h-[4.75rem] max-w-6xl items-center justify-between gap-4 px-5 md:px-8">
          <Link to="/" className="shrink-0" onClick={() => setMobileNav(false)}>
            <BrandLogo tone="dark" tag="" size="sm" />
          </Link>

          <nav className="hidden items-center gap-7 text-[14px] text-white/55 lg:flex">
            <a href="#use-cases" className="transition-colors hover:text-white">
              {t.nav.useCases}
            </a>
            <a href="#features" className="transition-colors hover:text-white">
              {t.nav.features}
            </a>
            <a href="#how-it-works" className="transition-colors hover:text-white">
              {t.hero.howItWorks}
            </a>
            <a
              href={docUrl}
              target="_blank"
              rel="noreferrer"
              className="transition-colors hover:text-white"
            >
              {t.nav.docs}
            </a>
            <a href="#contact" className="transition-colors hover:text-white">
              {t.nav.contact}
            </a>
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <div className="flex items-center rounded-full border border-white/12 p-0.5 text-[12px] font-medium">
              <button
                type="button"
                onClick={() => setLang('en')}
                className={cn(
                  'rounded-full px-2.5 py-1 transition-colors',
                  lang === 'en' ? 'bg-white text-[#0a0a0a]' : 'text-white/65 hover:text-white',
                )}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLang('zh')}
                className={cn(
                  'rounded-full px-2.5 py-1 transition-colors',
                  lang === 'zh' ? 'bg-white text-[#0a0a0a]' : 'text-white/65 hover:text-white',
                )}
              >
                中文
              </button>
            </div>

            {token ? (
              <Link
                to="/home"
                className="hidden h-9 items-center rounded-full border border-white/22 px-4 text-[13px] font-medium text-white/85 transition-colors hover:bg-white/[0.06] sm:inline-flex"
              >
                {t.nav.console}
              </Link>
            ) : null}

            <button
              type="button"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-white/12 text-white/70 lg:hidden"
              aria-label={lang === 'zh' ? '菜单' : 'Menu'}
              onClick={() => setMobileNav((v) => !v)}
            >
              {mobileNav ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {mobileNav ? (
          <div className="border-t border-white/[0.06] px-5 py-4 lg:hidden">
            <div className="flex flex-col gap-3 text-[15px] text-white/70">
              <a href="#use-cases" onClick={() => setMobileNav(false)}>
                {t.nav.useCases}
              </a>
              <a href="#features" onClick={() => setMobileNav(false)}>
                {t.nav.features}
              </a>
              <a href="#how-it-works" onClick={() => setMobileNav(false)}>
                {t.hero.howItWorks}
              </a>
              <a href={docUrl} target="_blank" rel="noreferrer">
                {t.nav.docs}
              </a>
              <a href="#contact" onClick={() => setMobileNav(false)}>
                {t.nav.contact}
              </a>
              {token ? (
                <Link
                  to="/home"
                  onClick={() => setMobileNav(false)}
                  className="inline-flex h-10 items-center justify-center rounded-full border border-white/22 text-[14px] font-medium text-white/85"
                >
                  {t.nav.console}
                </Link>
              ) : null}
            </div>
          </div>
        ) : null}
      </header>
      {/* fixed 顶栏占位，避免首屏内容被挡住 */}
      <div className="h-[4.75rem] shrink-0" aria-hidden />

      <main className="relative z-10">
        {/* Hero — 标题 → CTA → 信封开合抬出指令卡 */}
        <section className="mx-auto flex max-w-6xl flex-col items-center px-5 pb-16 pt-12 text-center md:px-8 md:pb-24 md:pt-16">
          <motion.h1
            initial={reduceMotion ? false : { opacity: 0, y: 22 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-3xl text-[2.4rem] font-semibold leading-[1.12] tracking-tight text-white sm:text-[3.1rem] md:text-[3.6rem]"
          >
            {t.hero.title}
          </motion.h1>
          <motion.p
            initial={reduceMotion ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: reduceMotion ? 0 : 0.08, ease: [0.16, 1, 0.3, 1] }}
            className="mt-5 max-w-xl text-[1.1rem] font-medium leading-snug tracking-tight text-white/55 sm:text-[1.3rem]"
          >
            {t.hero.subtitle}
          </motion.p>

          <motion.div
            initial={reduceMotion ? false : { opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: reduceMotion ? 0 : 0.16, ease: [0.16, 1, 0.3, 1] }}
            className="w-full"
          >
            <HeroConnectPrompt lang={lang} />
          </motion.div>
        </section>

        {/* 顺序：Hero → 信任 → 场景 → 能力 → 上手步骤 → 代码 → 收口 */}

        {/* Logo wall — trust */}
        <section className="border-y border-white/[0.06] py-14">
          <div className="mx-auto max-w-6xl px-5 md:px-8">
            <p className="text-center text-[13px] font-medium uppercase tracking-[0.14em] text-white/45">
              {t.logos.title}
            </p>
            <div className="mt-8">
              <PlaceholderLogos />
            </div>
          </div>
        </section>

        {/* Use cases — what you can do */}
        <section
          id="use-cases"
          className="scroll-mt-24 border-y border-white/[0.06] bg-white/[0.015] py-20 md:py-28"
        >
          <div className="mx-auto max-w-6xl px-5 md:px-8">
            <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-white/40">
              {t.useCases.eyebrow}
            </p>
            <h2 className="mt-3 max-w-2xl text-[2rem] font-semibold tracking-tight md:text-[2.35rem]">
              {t.useCases.title}
            </h2>

            <div className="mt-10 flex flex-col gap-8 lg:flex-row lg:items-stretch lg:gap-10">
              {/* 窄屏先看演示，宽屏仍「说明在左 / 演示在右」 */}
              <div
                className="order-2 flex shrink-0 flex-col lg:order-1 lg:w-[18.5rem]"
                onMouseEnter={() => setUseCasePaused(true)}
                onMouseLeave={() => setUseCasePaused(false)}
                onFocusCapture={() => setUseCasePaused(true)}
                onBlurCapture={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                    setUseCasePaused(false)
                  }
                }}
              >
                {t.useCases.items.map((item, i) => {
                  const active = useCase === i
                  return (
                    <div key={item.title} className="border-b border-white/[0.08]">
                      <button
                        type="button"
                        onMouseEnter={() => selectUseCase(i)}
                        onFocus={() => selectUseCase(i)}
                        onClick={() => selectUseCase(i)}
                        className={cn(
                          'flex w-full items-baseline gap-3 py-4 text-left text-[15px] font-medium transition-colors',
                          active ? 'text-white' : 'text-white/40 hover:text-white/70',
                        )}
                      >
                        <span className="w-7 shrink-0 tabular-nums text-[13px] opacity-50">
                          {String(i + 1).padStart(2, '0')}
                        </span>
                        <span>{item.title}</span>
                      </button>
                      <AnimatePresence initial={false}>
                        {active ? (
                          <motion.div
                            key={`body-${i}`}
                            initial={reduceMotion ? false : { height: 0, opacity: 0 }}
                            animate={{ height: 'auto', opacity: 1 }}
                            exit={reduceMotion ? undefined : { height: 0, opacity: 0 }}
                            transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
                            className="overflow-hidden"
                          >
                            <div className="pb-5 pl-10">
                              <p className="text-[14px] leading-relaxed text-white/50">{item.body}</p>
                              {item.note ? (
                                <p className="mt-2 text-[12px] text-white/45">{item.note}</p>
                              ) : null}
                              <a
                                href="#how-it-works"
                                onClick={goHowItWorks}
                                className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-full border border-white/22 px-3.5 text-[13px] font-medium text-white/85 transition-colors hover:bg-white/[0.06]"
                              >
                                {t.hero.howItWorks}
                                <ArrowRight className="h-3.5 w-3.5 opacity-60" />
                              </a>
                            </div>
                          </motion.div>
                        ) : null}
                      </AnimatePresence>
                    </div>
                  )
                })}
              </div>

              <div className="relative order-1 min-h-[300px] flex-1 overflow-hidden rounded-2xl border border-white/[0.08] lg:order-2 lg:min-h-[340px]">
                <UseCaseDemo index={useCase} lang={lang} />
                {!reduceMotion ? (
                  <div
                    aria-hidden
                    className="absolute inset-x-0 bottom-0 z-10 h-[2px] overflow-hidden bg-white/[0.06]"
                  >
                    <motion.div
                      key={`prog-${useCase}-${useCasePaused}`}
                      className="h-full bg-white/35"
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: useCasePaused ? 0 : 1 }}
                      transition={
                        useCasePaused
                          ? { duration: 0.15 }
                          : { duration: 9, ease: 'linear' }
                      }
                      style={{ originX: 0 }}
                    />
                  </div>
                ) : null}
              </div>
            </div>
          </div>
        </section>

        {/* Highlights — 产品特色（与上方「场景」区分：场景=能做什么，特色=我们有何不同） */}
        <section id="features" className="scroll-mt-24 py-20 md:py-28">
          <div className="mx-auto max-w-6xl px-5 md:px-8">
            <Reveal>
              <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-white/40">
                {t.features.eyebrow}
              </p>
              <h2 className="mt-3 max-w-2xl text-[2rem] font-semibold tracking-tight md:text-[2.35rem]">
                {t.features.title}
              </h2>
            </Reveal>

            <Reveal delay={reduceMotion ? 0 : 0.06} className="mt-12">
              <div className="grid gap-8 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)] lg:gap-12">
                <div className="flex flex-col border-t border-white/[0.08]">
                  {t.features.items.map((item, i) => {
                    const Icon = FEATURE_ICONS[i] ?? Inbox
                    const active = featureTab === i
                    return (
                      <button
                        key={item.title}
                        type="button"
                        onClick={() => setFeatureTab(i)}
                        onMouseEnter={() => setFeatureTab(i)}
                        className={cn(
                          'flex w-full items-start gap-4 border-b border-white/[0.08] py-4 text-left transition-colors',
                          active ? 'bg-white/[0.03]' : 'hover:bg-white/[0.02]',
                        )}
                      >
                        <span
                          className={cn(
                            'mt-0.5 font-mono text-[12px] tabular-nums',
                            active ? 'text-[#7eb6ff]' : 'text-white/45',
                          )}
                        >
                          {String(i + 1).padStart(2, '0')}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span
                            className={cn(
                              'flex items-center gap-2 text-[15px] font-semibold tracking-tight',
                              active ? 'text-white' : 'text-white/55',
                            )}
                          >
                            <Icon className={cn('h-4 w-4 shrink-0', active ? 'text-[#7eb6ff]' : 'text-white/45')} />
                            {item.title}
                          </span>
                          <span
                            className={cn(
                              'mt-1.5 block text-[13px] leading-relaxed lg:hidden',
                              active ? 'text-white/55' : 'text-white/45',
                            )}
                          >
                            {item.body}
                          </span>
                        </span>
                      </button>
                    )
                  })}
                </div>

                <div className="relative hidden min-h-[280px] overflow-hidden rounded-2xl border border-white/[0.1] bg-[#0c0c0c] lg:block">
                  <div
                    aria-hidden
                    className="pointer-events-none absolute inset-0 opacity-40"
                    style={{
                      background:
                        'radial-gradient(ellipse 70% 60% at 80% 20%, rgba(26,115,232,0.18), transparent 55%)',
                    }}
                  />
                  <AnimatePresence mode="wait">
                    <motion.div
                      key={featureTab}
                      {...(fadeSwap ?? {})}
                      className="relative flex h-full flex-col justify-between p-8 md:p-10"
                    >
                      {(() => {
                        const Icon = FEATURE_ICONS[featureTab] ?? Inbox
                        const item = t.features.items[featureTab]
                        if (!item) return null
                        return (
                          <>
                            <div>
                              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-white/12 bg-white/[0.04]">
                                <Icon className="h-5 w-5 text-[#7eb6ff]" />
                              </span>
                              <p className="mt-6 font-mono text-[12px] tabular-nums text-white/45">
                                {String(featureTab + 1).padStart(2, '0')} /{' '}
                                {String(t.features.items.length).padStart(2, '0')}
                              </p>
                              <h3 className="mt-2 text-[1.65rem] font-semibold tracking-tight text-white">
                                {item.title}
                              </h3>
                              <p className="mt-4 max-w-md text-[15px] leading-relaxed text-white/55">
                                {item.body}
                              </p>
                            </div>
                            <a
                              href="#how-it-works"
                              className="mt-8 inline-flex items-center gap-1.5 text-[13px] font-medium text-[#7eb6ff] hover:underline"
                            >
                              {t.hero.howItWorks}
                              <ArrowRight className="h-3.5 w-3.5" />
                            </a>
                          </>
                        )
                      })()}
                    </motion.div>
                  </AnimatePresence>
                </div>
              </div>
            </Reveal>
          </div>
        </section>

        {/* How it works — timeline, not card grid */}
        <section
          id="how-it-works"
          className="scroll-mt-24 border-y border-white/[0.06] bg-white/[0.015] py-20 md:py-28"
        >
          <div className="mx-auto max-w-6xl px-5 md:px-8">
            <Reveal>
              <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-white/40">
                {t.how.eyebrow}
              </p>
              <h2 className="mt-3 max-w-2xl text-[2rem] font-semibold tracking-tight md:text-[2.35rem]">
                {t.how.title}
              </h2>
            </Reveal>

            <Reveal delay={reduceMotion ? 0 : 0.08} className="mt-14">
              <ol className="relative grid gap-10 sm:grid-cols-3 lg:gap-8">
                <div
                  aria-hidden
                  className="pointer-events-none absolute top-[18px] right-0 left-0 hidden h-px bg-gradient-to-r from-white/20 via-white/10 to-transparent sm:block"
                />
                {t.how.steps.map((step, i) => (
                  <li key={step.title} className="relative">
                    <div className="relative z-[1] flex h-9 w-9 items-center justify-center rounded-full border border-white/20 bg-[#0a0a0a] font-mono text-[12px] tabular-nums text-white/70">
                      {String(i + 1).padStart(2, '0')}
                    </div>
                    <h3 className="mt-5 text-[16px] font-semibold tracking-tight text-white">
                      {step.title}
                    </h3>
                    <p className="mt-2.5 text-[14px] leading-relaxed text-white/50">{step.body}</p>
                  </li>
                ))}
              </ol>
            </Reveal>
          </div>
        </section>

        {/* Contact */}
        <section
          id="contact"
          className="scroll-mt-24 border-t border-white/[0.06] py-20 md:py-28"
        >
          <div className="mx-auto max-w-6xl px-5 md:px-8">
            <Reveal>
              <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-white/40">
                {t.contact.eyebrow}
              </p>
              <h2 className="mt-3 max-w-2xl text-[2rem] font-semibold tracking-tight md:text-[2.35rem]">
                {t.contact.title}
              </h2>
              <p className="mt-3 max-w-xl whitespace-pre-line text-[15px] leading-relaxed text-white/50">
                {t.contact.body}
              </p>
              <dl className="mt-8 max-w-lg">
                <div>
                  <dt className="text-[12px] font-medium uppercase tracking-[0.12em] text-white/45">
                    {t.contact.emailLabel}
                  </dt>
                  <dd className="mt-2">
                    <a
                      href={`mailto:${CONTACT_EMAIL}`}
                      className="font-mono text-[15px] text-white transition-colors hover:text-[#7eb6ff]"
                    >
                      {CONTACT_EMAIL}
                    </a>
                  </dd>
                </div>
              </dl>
            </Reveal>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-white/[0.06] py-10">
        <div className="mx-auto max-w-6xl px-5 md:px-8">
          <p className="text-center text-[12px] text-white/45">
            © {new Date().getFullYear()} llmworld · {t.footer.rights}
          </p>
        </div>
      </footer>

    </div>
  )
}
