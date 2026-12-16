import path from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const rootDir = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  // 公网挂在 https://agentmail.llmworld.net/ops/
  base: '/ops/',
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(rootDir, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/v0': {
        target: process.env.VITE_DEV_PROXY || 'https://agentmail.llmworld.net',
        changeOrigin: true,
        secure: true,
      },
      '/v1': {
        target: process.env.VITE_DEV_PROXY || 'https://agentmail.llmworld.net',
        changeOrigin: true,
        secure: true,
      },
    },
  },
})
