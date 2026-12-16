/**
 * Agent marks on the envelope flap (same plate as「给 AI Agent 的信」).
 * Icon-only — recognizable brands, no captions.
 */
import claude from '@/assets/agent-logos/claude.svg'
import cursor from '@/assets/agent-logos/cursor.svg'
import deepseek from '@/assets/agent-logos/deepseek.svg'
import openai from '@/assets/agent-logos/openai.svg'
import workbuddy from '@/assets/agent-logos/workbuddy.svg'

const AGENTS: Array<{ name: string; label: string; src: string }> = [
  { name: 'cursor', label: 'Cursor', src: cursor },
  { name: 'openai', label: 'GPT', src: openai },
  { name: 'workbuddy', label: 'WorkBuddy', src: workbuddy },
  { name: 'claude', label: 'Claude', src: claude },
  { name: 'deepseek', label: 'DeepSeek', src: deepseek },
]

/** Rendered inside the front-flap face. */
export function AgentFamiliarOnFlap() {
  return (
    <ul
      aria-hidden
      className="absolute top-[20%] right-[4%] flex items-center gap-[2.4cqw]"
    >
      {AGENTS.map((a) => (
        <li key={a.name}>
          <img
            src={a.src}
            alt={a.label}
            title={a.label}
            className="size-[5.2cqw] opacity-75"
            draggable={false}
          />
        </li>
      ))}
    </ul>
  )
}
