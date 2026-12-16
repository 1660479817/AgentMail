#!/usr/bin/env node
/**
 * Vite resolves foo.js over foo.ts when both exist. Stale compiled .js next to
 * .ts/.tsx silently ships old UI. Fail the build if any shadows are present.
 */
import { existsSync, readdirSync, statSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const srcRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../src')
const shadows = []

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name)
    if (statSync(full).isDirectory()) {
      walk(full)
      continue
    }
    if (!name.endsWith('.js')) continue
    const base = full.slice(0, -3)
    if (existsSync(`${base}.ts`) || existsSync(`${base}.tsx`)) {
      shadows.push(path.relative(srcRoot, full))
    }
  }
}

walk(srcRoot)
if (shadows.length) {
  console.error('Stale compiled .js files shadow TypeScript sources (Vite will ignore .ts):')
  for (const s of shadows) console.error(`  - src/${s}`)
  console.error('Delete them and rebuild.')
  process.exit(1)
}
