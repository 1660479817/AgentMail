import { Building2, LayoutDashboard, LogOut } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

const nav = [
  { to: '/', label: '总览', icon: LayoutDashboard, end: true },
  { to: '/organizations', label: '账号', icon: Building2 },
]

export function AppShell() {
  const logout = useAuthStore((s) => s.logout)

  return (
    <div className="flex h-screen bg-[var(--color-background)]">
      <aside className="flex w-56 shrink-0 flex-col border-r border-[var(--color-border)] bg-white">
        <div className="border-b border-[var(--color-border)] px-5 py-5">
          <div className="text-lg font-semibold tracking-tight text-[var(--color-primary)]">
            llmworld
          </div>
          <div className="mt-0.5 text-xs text-[var(--color-muted-foreground)]">
            运营控制台
          </div>
        </div>
        <nav className="flex flex-1 flex-col gap-1 p-3">
          {nav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-[var(--color-accent)] text-[var(--color-primary)]'
                    : 'text-[var(--color-foreground)]/75 hover:bg-[var(--color-muted)] hover:text-[var(--color-foreground)]',
                )
              }
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-[var(--color-border)] p-3">
          <Button variant="ghost" className="w-full justify-start" onClick={logout}>
            <LogOut className="h-4 w-4" />
            退出登录
          </Button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-auto p-6 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
