import { useEffect, useState } from 'react'
import { ChevronRight, LogOut, Menu, Plus, Settings2, Users, X } from 'lucide-react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { apiFetch, apiFetchBlob, ownerApi } from '@/lib/api'
import { OWNER_PROFILE_CHANGED } from '@/lib/avatar'
import { OWNER_SESSION_EXPIRED } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

type InboxItem = {
  inbox_id: string
  email: string
  display_name?: string | null
  status: string
}

type MeBrief = {
  email?: string | null
  nickname?: string | null
  has_avatar?: boolean
}

export function AppShell() {
  const token = useAuthStore((s) => s.token)
  const email = useAuthStore((s) => s.email)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()
  const location = useLocation()
  const [inboxes, setInboxes] = useState<InboxItem[]>([])
  const [nickname, setNickname] = useState<string | null>(null)
  const [avatarSrc, setAvatarSrc] = useState<string | null>(null)
  const [navOpen, setNavOpen] = useState(false)

  useEffect(() => {
    if (!token) return
    let cancelled = false
    const refresh = () => {
      apiFetch<{ inboxes: InboxItem[] }>('/v0/extensions/llmworld/owner/inboxes', token)
        .then((d) => {
          if (!cancelled) setInboxes(d.inboxes || [])
        })
        .catch(() => {
          if (!cancelled) setInboxes([])
        })
    }
    refresh()
    window.addEventListener('owner-inboxes-changed', refresh)
    return () => {
      cancelled = true
      window.removeEventListener('owner-inboxes-changed', refresh)
    }
  }, [token])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    let objectUrl: string | null = null

    const refreshProfile = async () => {
      try {
        const me = await apiFetch<MeBrief>('/v0/extensions/llmworld/owner/me', token)
        if (cancelled) return
        setNickname(me.nickname || me.email || email)
        if (me.has_avatar) {
          const blob = await apiFetchBlob(
            '/v0/extensions/llmworld/owner/me/avatar',
            token,
          )
          if (cancelled) return
          if (objectUrl) URL.revokeObjectURL(objectUrl)
          objectUrl = URL.createObjectURL(blob)
          setAvatarSrc(objectUrl)
        } else {
          if (objectUrl) URL.revokeObjectURL(objectUrl)
          objectUrl = null
          setAvatarSrc(null)
        }
      } catch {
        if (!cancelled) {
          setNickname(email)
          setAvatarSrc(null)
        }
      }
    }

    refreshProfile()
    window.addEventListener(OWNER_PROFILE_CHANGED, refreshProfile)
    return () => {
      cancelled = true
      window.removeEventListener(OWNER_PROFILE_CHANGED, refreshProfile)
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [token, email])

  useEffect(() => {
    const onExpired = () => {
      logout()
      navigate('/login', { replace: true })
    }
    window.addEventListener(OWNER_SESSION_EXPIRED, onExpired)
    return () => window.removeEventListener(OWNER_SESSION_EXPIRED, onExpired)
  }, [logout, navigate])

  useEffect(() => {
    setNavOpen(false)
  }, [location.pathname, location.search])

  async function onLogout() {
    try {
      if (token) await ownerApi.logout(token)
    } catch {
      /* ignore */
    }
    logout()
    navigate('/login', { replace: true })
  }

  const sidebar = (
    <aside className="flex h-full w-[260px] shrink-0 flex-col border-r border-[#ebecef] bg-[#f0f1f3]">
      <div className="flex items-center justify-between px-5 pb-2 pt-5">
        <div className="text-[15px] font-medium tracking-wide text-[#6b7280]">控制台</div>
        <button
          type="button"
          className="rounded-lg p-1.5 text-[#6b7280] hover:bg-white/80 md:hidden"
          aria-label="关闭菜单"
          onClick={() => setNavOpen(false)}
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 overflow-auto px-3 pb-3">
        <p className="mb-1.5 px-3 text-[13px] font-medium uppercase tracking-wide text-[#9aa1ab]">
          邮箱
        </p>
        <div className="space-y-1">
          {inboxes.length === 0 ? (
            <p className="px-3 py-3 text-xs text-[var(--color-muted-foreground)]">
              暂无邮箱，去「邮箱管理」新建
            </p>
          ) : (
            inboxes.map((box) => (
              <NavLink
                key={box.inbox_id}
                to={`/inboxes/${encodeURIComponent(box.inbox_id)}`}
                onClick={() => setNavOpen(false)}
                className={({ isActive }) =>
                  cn(
                    'block rounded-xl px-3 py-2.5 transition-colors',
                    isActive ? 'bg-white shadow-sm' : 'hover:bg-white/70',
                  )
                }
              >
                <div className="truncate text-[15px] font-medium text-[#1f1f1f]">
                  {box.email}
                </div>
                {box.display_name ? (
                  <div className="mt-0.5 truncate text-[13px] text-[#8b919a]">
                    {box.display_name}
                  </div>
                ) : null}
              </NavLink>
            ))
          )}
        </div>

        <p className="mb-1.5 mt-4 px-3 text-[13px] font-medium uppercase tracking-wide text-[#9aa1ab]">
          管理
        </p>
        <div className="space-y-1.5">
          <NavLink
            to="/mailboxes"
            onClick={() => setNavOpen(false)}
            className={({ isActive }) =>
              cn(
                'group flex items-center gap-2 rounded-xl px-3 py-2.5 text-[15px] font-medium transition-colors',
                isActive
                  ? 'bg-white text-[#1f1f1f] shadow-sm'
                  : 'text-[#3c424d] hover:bg-white/70',
              )
            }
          >
            <Settings2 className="h-4 w-4 shrink-0 opacity-70" />
            <span className="flex-1">邮箱管理</span>
            <button
              type="button"
              title="新建邮箱地址"
              className="rounded-md p-0.5 text-[#8b919a] hover:bg-[#e8eaed] hover:text-[#1f1f1f]"
              onClick={(e) => {
                e.preventDefault()
                e.stopPropagation()
                setNavOpen(false)
                navigate('/mailboxes?new=1')
              }}
            >
              <Plus className="h-4 w-4" />
            </button>
          </NavLink>
          <NavLink
            to="/contacts"
            onClick={() => setNavOpen(false)}
            className={({ isActive }) =>
              cn(
                'group flex items-center gap-2 rounded-xl px-3 py-2.5 text-[15px] font-medium transition-colors',
                isActive
                  ? 'bg-white text-[#1f1f1f] shadow-sm'
                  : 'text-[#3c424d] hover:bg-white/70',
              )
            }
          >
            <Users className="h-4 w-4 shrink-0 opacity-70" />
            <span className="flex-1">联系人</span>
            <button
              type="button"
              title="添加联系人"
              className="rounded-md p-0.5 text-[#8b919a] hover:bg-[#e8eaed] hover:text-[#1f1f1f]"
              onClick={(e) => {
                e.preventDefault()
                e.stopPropagation()
                setNavOpen(false)
                navigate('/contacts?new=1')
              }}
            >
              <Plus className="h-4 w-4" />
            </button>
          </NavLink>
        </div>
      </div>

      <div className="space-y-1 border-t border-[#e4e6ea] p-3">
        <NavLink
          to="/account"
          onClick={() => setNavOpen(false)}
          className="flex items-center gap-2 rounded-xl px-2 py-2 transition-colors hover:bg-white/80"
        >
          {avatarSrc ? (
            <img
              src={avatarSrc}
              alt=""
              className="h-8 w-8 rounded-full object-cover ring-1 ring-[#d9dee7]"
            />
          ) : (
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#dde3ea] text-xs font-semibold text-[#4b5563]">
              {(nickname || email || 'U').slice(0, 1).toUpperCase()}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="truncate text-[14px] font-medium text-[#1f1f1f]">
              {nickname || email || '账号'}
            </div>
            <div className="text-[12px] text-[#8b919a]">账号设置</div>
          </div>
          <ChevronRight className="h-4 w-4 text-[#b0b5bd]" />
        </NavLink>
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start text-[#6b7280]"
          onClick={onLogout}
        >
          <LogOut className="h-3.5 w-3.5" />
          退出登录
        </Button>
      </div>
    </aside>
  )

  return (
    <div className="flex h-screen bg-[#f7f8fa]">
      <div className="hidden md:flex">{sidebar}</div>

      {navOpen ? (
        <div className="fixed inset-0 z-40 md:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-black/35"
            aria-label="关闭菜单"
            onClick={() => setNavOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 shadow-xl">{sidebar}</div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-[#ebecef] bg-[#f7f8fa] px-4 py-3 md:hidden">
          <button
            type="button"
            className="rounded-lg p-2 text-[#3c424d] hover:bg-white"
            aria-label="打开菜单"
            onClick={() => setNavOpen(true)}
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0 flex-1 truncate text-sm font-medium text-[#1f1f1f]">
            {nickname || email || '控制台'}
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-auto bg-[#f7f8fa] p-4 md:p-5 lg:p-7">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
