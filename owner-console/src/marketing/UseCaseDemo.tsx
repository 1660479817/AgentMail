import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import type { Lang } from '@/marketing/i18n'

type DemoCopy = {
  windowTitle: string
  scaleLabel: string
  scaleUnit: string
  scaleLive: string
  scaleRows: Array<{ agent: string; to: string; kind: string }>
  processLabel: string
  processDone: string
  processRows: Array<{ from: string; action: string }>
  digestLabel: string
  digestSubject: string
  digestTo: string
  digestBullets: string[]
  outbound: string
  opens: string
  privateHint: string
}

const DEMO: Record<Lang, DemoCopy> = {
  en: {
    windowTitle: 'Mail',
    scaleLabel: 'Sending today',
    scaleUnit: 'emails',
    scaleLive: 'live',
    scaleRows: [
      { agent: 'sales-01@', to: 'alex@acme.com', kind: 'Outreach' },
      { agent: 'notify-07@', to: 'team@startup.io', kind: 'Notify' },
      { agent: 'follow-03@', to: 'mia@north.co', kind: 'Follow-up' },
      { agent: 'sales-12@', to: 'ops@field.dev', kind: 'Outreach' },
    ],
    processLabel: 'Inbox · processing',
    processDone: 'done',
    processRows: [
      { from: 'billing@vendor.com', action: 'Labeled · Invoice' },
      { from: 'ops@acme.com', action: 'Routed · Escalation' },
      { from: 'noreply@saas.io', action: 'Summarized' },
      { from: 'hr@company.com', action: 'Queued · Approval' },
    ],
    digestLabel: 'Daily digest',
    digestSubject: 'Today’s brief · 3 worth reading',
    digestTo: 'To: you@company.com',
    digestBullets: [
      'Industry brief — 2 signals',
      'Price alert — steel −1.2%',
      'Competitor — new pricing page',
    ],
    outbound: 'sending',
    opens: 'opens',
    privateHint: 'private · only they can open',
  },
  zh: {
    windowTitle: '邮件',
    scaleLabel: '今日已发',
    scaleUnit: '封',
    scaleLive: '实时',
    scaleRows: [
      { agent: 'sales-01@', to: 'alex@acme.com', kind: '触达' },
      { agent: 'notify-07@', to: 'team@startup.io', kind: '通知' },
      { agent: 'follow-03@', to: 'mia@north.co', kind: '跟进' },
      { agent: 'sales-12@', to: 'ops@field.dev', kind: '触达' },
    ],
    processLabel: '收件箱 · 处理中',
    processDone: '已完成',
    processRows: [
      { from: 'billing@vendor.com', action: '已打标 · 发票' },
      { from: 'ops@acme.com', action: '已分流 · 升级' },
      { from: 'noreply@saas.io', action: '已摘要' },
      { from: 'hr@company.com', action: '已入队 · 审批' },
    ],
    digestLabel: '每日摘要',
    digestSubject: '今日简报 · 3 条值得看',
    digestTo: '收件人：you@company.com',
    digestBullets: ['行业简报 — 2 个信号', '价格提醒 — 钢材 −1.2%', '竞品更新 — 新定价页'],
    outbound: '发出',
    opens: '打开',
    privateHint: '加密投递 · 仅对方可看',
  },
}

/** 右侧场景示意：跟左侧 Tab 对应，做成「迷你邮件客户端」窗体，随营销页语言切换。 */
export function UseCaseDemo({ index, lang }: { index: number; lang: Lang }) {
  const reduce = useReducedMotion()
  const d = DEMO[lang]

  const subtitle =
    index === 0
      ? d.scaleLabel
      : index === 1
        ? d.processLabel
        : index === 2
          ? d.digestSubject
          : null

  return (
    <div className="relative flex h-full min-h-[300px] items-stretch overflow-hidden bg-[#0f1218] p-4 md:min-h-[340px] md:p-5">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-50"
        style={{
          background:
            'radial-gradient(ellipse 70% 60% at 50% 35%, rgba(26,115,232,0.14), transparent 70%)',
        }}
      />
      <AnimatePresence mode="wait">
        <motion.div
          key={`${lang}-${index}`}
          className="relative flex w-full flex-col overflow-hidden rounded-xl border border-white/12 bg-[#161a22] shadow-[0_20px_50px_rgba(0,0,0,0.35)]"
          initial={reduce ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduce ? undefined : { opacity: 0, y: -8 }}
          transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="flex items-center gap-2 border-b border-white/[0.08] px-3.5 py-2.5">
            <span className="flex gap-1.5" aria-hidden>
              <span className="size-2 rounded-full bg-white/20" />
              <span className="size-2 rounded-full bg-white/20" />
              <span className="size-2 rounded-full bg-white/20" />
            </span>
            <span className="min-w-0 flex-1 truncate text-center text-[12px] font-medium text-white/45">
              {d.windowTitle}
              {subtitle ? ` · ${subtitle}` : null}
            </span>
            <span className="w-10" aria-hidden />
          </div>
          <div className="flex-1 p-4 md:p-5">
            {index === 0 ? <SceneScale reduce={!!reduce} d={d} /> : null}
            {index === 1 ? <SceneProcess reduce={!!reduce} d={d} /> : null}
            {index === 2 ? <SceneDigest reduce={!!reduce} d={d} /> : null}
            {index === 3 ? <SceneHandoff reduce={!!reduce} d={d} /> : null}
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  )
}

function SceneScale({ reduce, d }: { reduce: boolean; d: DemoCopy }) {
  return (
    <div className="space-y-3">
      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="text-[12px] uppercase tracking-wide text-white/45">{d.scaleLabel}</div>
          <motion.div
            className="mt-1 font-mono text-[28px] font-semibold tracking-tight text-white"
            initial={reduce ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
          >
            12.4k
            <span className="ml-2 text-[13px] font-medium text-white/40">{d.scaleUnit}</span>
          </motion.div>
        </div>
        <motion.div
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: reduce ? 0 : 0.2 }}
          className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-2.5 py-1 text-[12px] text-emerald-200/90"
        >
          {d.scaleLive}
        </motion.div>
      </div>
      <div className="space-y-1.5">
        {d.scaleRows.map((r, i) => (
          <motion.div
            key={`${r.agent}-${r.to}`}
            initial={reduce ? false : { opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: reduce ? 0 : 0.12 + i * 0.14, duration: 0.35 }}
            className="flex items-center gap-2 rounded-lg border border-white/[0.08] bg-black/35 px-3 py-2"
          >
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#1A73E8]" />
            <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-white/70">
              {r.agent} → {r.to}
            </span>
            <span className="shrink-0 text-[12px] text-white/45">{r.kind}</span>
          </motion.div>
        ))}
      </div>
    </div>
  )
}

function SceneProcess({ reduce, d }: { reduce: boolean; d: DemoCopy }) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2 text-[12px] text-white/45">
        <span className="inline-flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400/80" />
          {d.processLabel}
        </span>
        <span className="font-mono text-[11px] text-white/35">agent@llmworld.net</span>
      </div>
      <div className="space-y-1.5">
        {d.processRows.map((r, i) => (
          <motion.div
            key={`${r.from}-${r.action}`}
            initial={reduce ? false : { opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: reduce ? 0 : 0.1 + i * 0.14, duration: 0.35 }}
            className="flex items-center gap-2 rounded-lg border border-white/[0.08] bg-black/35 px-3 py-2"
          >
            <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-white/70">{r.from}</span>
            <span className="shrink-0 rounded-md border border-emerald-400/25 bg-emerald-400/10 px-2 py-0.5 text-[11px] text-emerald-200/90">
              {r.action}
            </span>
          </motion.div>
        ))}
      </div>
      <motion.div
        initial={reduce ? false : { opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: reduce ? 0 : 0.7 }}
        className="text-right text-[12px] text-white/40"
      >
        4 / 4 {d.processDone}
      </motion.div>
    </div>
  )
}

function SceneDigest({ reduce, d }: { reduce: boolean; d: DemoCopy }) {
  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#1A73E8]/30 bg-[#1A73E8]/10 p-3.5">
        <div className="text-[12px] text-[#7eb6ff]/90">{d.digestLabel}</div>
        <div className="mt-2 text-[13px] font-medium text-white/90">{d.digestSubject}</div>
        <div className="mt-1 text-[12px] text-white/45">{d.digestTo}</div>
      </div>
      <div className="space-y-1.5">
        {d.digestBullets.map((b, i) => (
          <motion.div
            key={b}
            initial={reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: reduce ? 0 : 0.15 + i * 0.16, duration: 0.35 }}
            className="flex items-start gap-2 rounded-lg border border-white/[0.08] bg-black/35 px-3 py-2.5 text-[12px] leading-snug text-white/75"
          >
            <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#1A73E8]" />
            <span>{b}</span>
          </motion.div>
        ))}
      </div>
    </div>
  )
}

function SceneHandoff({ reduce, d }: { reduce: boolean; d: DemoCopy }) {
  return (
    <div className="relative flex items-center justify-between gap-3 px-1 pt-2">
      <AgentChip label="research@" sub={d.outbound} />
      <div className="relative h-16 flex-1">
        <div className="absolute top-1/2 right-0 left-0 h-px -translate-y-1/2 bg-white/10" />
        <motion.div
          className="absolute top-1/2 left-0 flex -translate-y-1/2 items-center justify-center"
          initial={reduce ? { left: '42%' } : { left: '0%' }}
          animate={{ left: ['0%', '70%', '70%'] }}
          transition={
            reduce
              ? { duration: 0 }
              : { duration: 2.4, times: [0, 0.7, 1], ease: 'easeInOut', repeat: Infinity, repeatDelay: 1.2 }
          }
          style={{ width: 36 }}
        >
          <div className="rounded-md border border-[#1A73E8]/45 bg-[#0a0a0a] px-1.5 py-1 shadow-[0_0_20px_rgba(26,115,232,0.25)]">
            <svg width="18" height="14" viewBox="0 0 18 14" fill="none" aria-hidden>
              <rect x="0.5" y="0.5" width="17" height="13" rx="2" stroke="#7eb6ff" />
              <path d="M1 2.5 L9 8 L17 2.5" stroke="#7eb6ff" strokeWidth="1" />
              <path d="M4 5.5h10M4 8h6" stroke="#7eb6ff" strokeOpacity="0.5" strokeWidth="1" />
            </svg>
          </div>
        </motion.div>
        <div className="absolute -bottom-1 left-1/2 -translate-x-1/2 whitespace-nowrap text-[12px] text-white/45">
          {d.privateHint}
        </div>
      </div>
      <AgentChip label="ops@" sub={d.opens} align="right" />
    </div>
  )
}

function AgentChip({
  label,
  sub,
  align = 'left',
}: {
  label: string
  sub: string
  align?: 'left' | 'right'
}) {
  return (
    <div className={align === 'right' ? 'text-right' : undefined}>
      <div className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/15 bg-white/[0.06] text-[12px] font-semibold text-white/70">
        AI
      </div>
      <div className="mt-2 font-mono text-[12px] text-white/70">{label}</div>
      <div className="text-[12px] text-white/45">{sub}</div>
    </div>
  )
}
