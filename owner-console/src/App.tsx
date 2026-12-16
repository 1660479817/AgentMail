import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { ToastHost } from '@/components/Toast'
import { LangProvider } from '@/i18n/lang'
import { LoginPage } from '@/pages/Login'
import { MarketingHomePage } from '@/pages/MarketingHome'
import { useAuthHydrated, useAuthStore } from '@/store/auth'

// 首页/登录同步加载，避免 /login 直开时 Suspense 空窗露出浅底
const ClaimPage = lazy(() =>
  import('@/pages/Claim').then((m) => ({ default: m.ClaimPage })),
)
const AppShell = lazy(() =>
  import('@/components/AppShell').then((m) => ({ default: m.AppShell })),
)
const HomeRedirect = lazy(() =>
  import('@/pages/HomeRedirect').then((m) => ({ default: m.HomeRedirect })),
)
const InboxWorkspacePage = lazy(() =>
  import('@/pages/InboxWorkspace').then((m) => ({ default: m.InboxWorkspacePage })),
)
const AccountPage = lazy(() =>
  import('@/pages/Account').then((m) => ({ default: m.AccountPage })),
)
const MarkdownDocPage = lazy(() =>
  import('@/pages/MarkdownDocPage').then((m) => ({ default: m.MarkdownDocPage })),
)

function RequireAuth({ children }: { children: ReactNode }) {
  const token = useAuthStore((s) => s.token)
  const hydrated = useAuthHydrated()
  if (!hydrated) return <RouteFallback />
  if (!token) return <Navigate to="/login" replace />
  return children
}

function RouteFallback() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-[#0a0a0a]">
      <span className="text-sm font-semibold uppercase tracking-[0.08em] text-white/55">
        AGENTPOST
      </span>
      <div
        className="h-0.5 w-28 overflow-hidden rounded-full bg-white/10"
        role="progressbar"
        aria-label="Loading"
      >
        <div className="h-full w-1/2 animate-[route-progress_1.1s_ease-in-out_infinite] rounded-full bg-white/45" />
      </div>
      <style>{`
        @keyframes route-progress {
          0% { transform: translateX(-120%); }
          100% { transform: translateX(220%); }
        }
      `}</style>
    </div>
  )
}

export default function App() {
  return (
    <LangProvider>
      <ToastHost />
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<MarketingHomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/claim/:token" element={<ClaimPage />} />
          {/* 公开 Markdown / llms.txt：浏览器导航时由 nginx 回落 SPA 再渲染 */}
          <Route path="/zh/:docFile" element={<MarkdownDocPage />} />
          <Route path="/en/:docFile" element={<MarkdownDocPage />} />
          <Route path="/skills/llmworld-mail/:docFile" element={<MarkdownDocPage />} />
          <Route path="/llms.txt" element={<MarkdownDocPage />} />
          <Route
            element={
              <RequireAuth>
                <AppShell />
              </RequireAuth>
            }
          >
            <Route path="/home" element={<HomeRedirect />} />
            <Route path="/inboxes/:inboxId" element={<InboxWorkspacePage />} />
            <Route path="/inboxes/:inboxId/:tab" element={<InboxWorkspacePage />} />
            {/* Legacy surfaces → per-inbox workspace */}
            <Route path="/mailboxes" element={<HomeRedirect />} />
            <Route path="/contacts" element={<HomeRedirect />} />
            <Route path="/webhooks" element={<HomeRedirect />} />
            <Route path="/account" element={<AccountPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </LangProvider>
  )
}
