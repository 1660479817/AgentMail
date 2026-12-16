import { copyFileSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const repo = join(root, '..')
const destDir = join(root, 'public')
const packMail = join(repo, 'agent-pack', 'llmworld-mail')

mkdirSync(join(destDir, 'zh'), { recursive: true })
mkdirSync(join(destDir, 'en'), { recursive: true })
mkdirSync(join(destDir, 'skills', 'llmworld-mail'), { recursive: true })

const pairs = [
  ['zh/AgentPost.md', 'zh/AgentPost.md'],
  ['en/AgentPost.md', 'en/AgentPost.md'],
  ['zh/agent-onboarding.md', 'zh/agent-onboarding.md'],
  ['en/agent-onboarding.md', 'en/agent-onboarding.md'],
]

for (const [srcRel, destRel] of pairs) {
  const src = join(repo, srcRel)
  const dest = join(destDir, destRel)
  if (!existsSync(src)) {
    console.error(`missing source doc: ${src}`)
    process.exit(1)
  }
  copyFileSync(src, dest)
  console.log(`synced ${src} → ${dest}`)
}

for (const name of ['SKILL.md', 'README.md']) {
  const src = join(packMail, name)
  const dest = join(destDir, 'skills', 'llmworld-mail', name)
  if (!existsSync(src)) {
    console.error(`missing pack file: ${src}`)
    process.exit(1)
  }
  copyFileSync(src, dest)
  console.log(`synced ${src} → ${dest}`)
}

for (const legacy of [
  'AgentMail.md',
  'AgentPost.md',
  'AGENT.md',
  'Agent.md',
  'zh/AgentMail.md',
  'en/AgentMail.md',
  'zh/mcp.md',
  'en/mcp.md',
]) {
  // Keep zh/en/AgentPost.md (synced above); only strip root-level AgentPost.md
  if (legacy === 'zh/AgentPost.md' || legacy === 'en/AgentPost.md') continue
  if (legacy === 'AgentPost.md') {
    const p = join(destDir, legacy)
    if (existsSync(p)) {
      rmSync(p)
      console.log(`removed legacy ${p}`)
    }
    continue
  }
  const p = join(destDir, legacy)
  if (existsSync(p)) {
    rmSync(p)
    console.log(`removed legacy ${p}`)
  }
}

const mcpSkillDir = join(destDir, 'skills', 'llmworld-mail-mcp')
if (existsSync(mcpSkillDir)) {
  rmSync(mcpSkillDir, { recursive: true, force: true })
  console.log(`removed ${mcpSkillDir}`)
}
