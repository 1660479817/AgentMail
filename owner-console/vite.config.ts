import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const rootDir = path.dirname(fileURLToPath(import.meta.url))

/** 按 favicon 文件内容写入 ?v=hash，换图后 URL 变，刷新即可绕过浏览器标签页图标缓存。 */
function faviconCacheBust(): Plugin {
  const faviconFile = path.resolve(rootDir, 'public/favicon.png')
  const rewrite = (html: string) => {
    let hash = 'dev'
    try {
      hash = createHash('sha256').update(readFileSync(faviconFile)).digest('hex').slice(0, 10)
    } catch {
      // public/favicon.png 缺失时保留原链接，避免本地空仓构建直接失败
    }
    return html.replace(
      /(<link\s+rel="icon"\s+href=")\/favicon\.png(?:\?v=[^"]*)?(")/,
      `$1/favicon.png?v=${hash}$2`,
    )
  }
  return {
    name: 'favicon-cache-bust',
    transformIndexHtml: {
      order: 'pre',
      handler: rewrite,
    },
  }
}

export default defineConfig({
  base: '/',
  plugins: [react(), tailwindcss(), faviconCacheBust()],
  resolve: {
    alias: {
      '@': path.resolve(rootDir, './src'),
    },
  },
  build: {
    // Don't modulepreload route/feature chunks from index.html (e.g. cropper).
    // Visitors on `/` should not race-download console-only code.
    modulePreload: {
      resolveDependencies: (_filename, deps) =>
        deps.filter(
          (dep) =>
            !dep.includes('cropper') &&
            !dep.includes('motion') &&
            !dep.includes('AvatarCrop') &&
            !dep.includes('MarketingHome') &&
            !dep.includes('AppShell') &&
            !dep.includes('Mailboxes') &&
            !dep.includes('Contacts') &&
            !dep.includes('Account') &&
            !dep.includes('Login') &&
            !dep.includes('Claim'),
        ),
    },
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/react-easy-crop')) return 'cropper'
          if (id.includes('node_modules/motion')) return 'motion'
          if (id.includes('node_modules/react-dom') || id.includes('node_modules/react/')) {
            return 'react'
          }
        },
      },
    },
  },
  server: {
    port: 5174,
    proxy: {
      '/v0': {
        target: process.env.VITE_DEV_PROXY || 'https://agentmail.llmworld.net',
        changeOrigin: true,
        secure: true,
      },
    },
  },
})
