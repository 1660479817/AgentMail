import { copyFileSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const repo = join(root, '..')
const destDir = join(root, 'public')

mkdirSync(join(destDir, 'zh'), { recursive: true })
mkdirSync(join(destDir, 'en'), { recursive: true })

const pairs = [
  ['zh/AgentMail.md', 'zh/AgentMail.md'],
  ['en/AgentMail.md', 'en/AgentMail.md'],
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

// Drop legacy flat copies so old names don't linger in dist/.
for (const legacy of ['AgentMail.md', 'AGENT.md', 'Agent.md']) {
  const p = join(destDir, legacy)
  if (existsSync(p)) {
    rmSync(p)
    console.log(`removed legacy ${p}`)
  }
}
