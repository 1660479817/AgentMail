import { useEffect, useState } from 'react'
import { ChevronRight, LogOut, Menu, Plus, X } from 'lucide-react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { MotionConfig } from 'motion/react'
import { BrandLogo } from '@/components/BrandLogo'
import { Button } from '@/components/ui/button'
import { LangSwitch } from '@/components/ui/lang-switch'
import { useConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { apiFetch, apiFetchBlob, ownerApi } from '@/lib/api'
import { OWNER_PROFILE_CHANGED } from '@/lib/avatar'
import { OWNER_SESSION_EXPIRED } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import { collectDeviceTokens, useDevicesStore } from '@/store/devices'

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
  const t = useConsoleCopy()
  const { lang, setLang } = useLang()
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
      const tokens = collectDeviceTokens()
      await Promise.all(
        tokens.map((deviceToken) =>
          ownerApi.revokeDevice(deviceToken).catch(() => undefined),
        ),
      )
    } catch {
      /* revoke failed — still drop the local session */
    }
    try {
      useDevicesStore.getState().clearDevices()
    } catch {
      /* ignore */
    }
    try {
      if (token) await ownerApi.logout(token)
    } catch {
      /* ignore */
    }
    logout()
    navigate('/', { replace: true })
  }

  function openCreateInbox() {
    setNavOpen(false)
    const match = location.pathname.match(/^\/inboxes\/([^/]+)/)
    if (match) {
      navigate(`/inboxes/${match[1]}?new=1`)
    } else if (inboxes[0]) {
      navigate(`/inboxes/${encodeURIComponent(inboxes[0].inbox_id)}?new=1`)
    } else {
      navigate('/home?new=1')
    }
  }

  const sidebar = (
    <aside className="flex h-full w-60 shrink-0 flex-col border-r border-white/[0.08] bg-ink-900 text-white">
      <div className="flex items-center justify-between gap-2 px-5 pb-2 pt-5">
        <BrandLogo
          size="sm"
          tone="dark"
          className="min-w-0 gap-2 [&_img]:h-8 [&_img]:w-8 [&_span:first-of-type]:truncate [&_span:first-of-type]:text-base"
        />
        <button
          type="button"
          className="shrink-0 rounded-lg p-1.5 text-white/55 hover:bg-white/10 hover:text-white md:hidden"
          aria-label={t.shell.closeMenu}
          onClick={() => setNavOpen(false)}
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 overflow-auto px-3 pb-3 pt-2">
        <div className="mb-1.5 flex items-center justify-between px-3">
          <p className="text-[12px] font-medium uppercase tracking-wide text-white/40">
            {t.shell.mailboxesSection}
          </p>
          <button
            type="button"
            aria-label={t.shell.newInboxTitle}
            title={t.shell.newInboxTitle}
            className="rounded-md p-1 text-white/70 hover:bg-white/10 hover:text-white"
            onClick={openCreateInbox}
          >
            <Plus className="h-4 w-4" />
          </button>
        </div>
        <div className="space-y-1">
          {inboxes.length === 0 ? (
            <p className="px-3 py-3 text-xs text-white/40">{t.shell.noInboxesHint}</p>
          ) : (
            inboxes.map((box) => {
              const to = `/inboxes/${encodeURIComponent(box.inbox_id)}`
              const active =
                location.pathname === to ||
                location.pathname.startsWith(`${to}/`)
              return (
              <NavLink
                key={box.inbox_id}
                to={to}
                onClick={() => setNavOpen(false)}
                className={cn(
                  'block rounded-xl px-3 py-2.5 transition-colors',
                  active ? 'bg-white/12' : 'hover:bg-white/[0.06]',
                )}
                title={box.email}
              >
                <div className="truncate text-sm font-medium text-white">
                  {box.display_name || box.email}
                </div>
                {box.display_name ? (
                  <div className="mt-0.5 truncate text-[13px] text-white/45">{box.email}</div>
                ) : null}
              </NavLink>
            )})
          )}
        </div>
      </div>

      <div className="space-y-1 border-t border-white/[0.08] p-3">
        <NavLink
          to="/account"
          onClick={() => setNavOpen(false)}
          className="flex items-center gap-2 rounded-xl px-2 py-2 transition-colors hover:bg-white/[0.06]"
        >
          {avatarSrc ? (
            <img
              src={avatarSrc}
              alt=""
              className="h-8 w-8 rounded-full object-cover ring-1 ring-white/15"
            />
          ) : (
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-white/12 text-xs font-semibold text-white/80">
              {(nickname || email || 'U').slice(0, 1).toUpperCase()}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="truncate text-[14px] font-medium text-white">
              {nickname || email || t.shell.accountFallback}
            </div>
            <div className="text-[12px] text-white/45">{t.shell.accountSettings}</div>
          </div>
          <ChevronRight className="h-4 w-4 text-white/35" />
        </NavLink>
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start text-white/55 hover:bg-white/[0.06] hover:text-white"
          onClick={onLogout}
        >
          <LogOut className="h-3.5 w-3.5" />
          {t.shell.signOut}
        </Button>
      </div>
    </aside>
  )

  return (
    <MotionConfig reducedMotion="user">
      <div data-theme="paper" className="flex h-screen bg-paper-100">
        <div className="hidden md:flex">{sidebar}</div>

        {navOpen ? (
          <div className="fixed inset-0 z-40 md:hidden">
            <button
              type="button"
              className="absolute inset-0 bg-black/45"
              aria-label={t.shell.closeMenu}
              onClick={() => setNavOpen(false)}
            />
            <div className="absolute inset-y-0 left-0 shadow-xl">{sidebar}</div>
          </div>
        ) : null}

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-14 items-center gap-3 border-b border-line bg-paper-100 px-4 md:px-6 lg:px-8">
            <button
              type="button"
              className="rounded-md p-2 text-text-2 hover:bg-white md:hidden"
              aria-label={t.shell.openMenu}
              onClick={() => setNavOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <BrandLogo size="sm" tone="light" className="min-w-0 md:hidden" />
            <div className="flex-1" />
            <LangSwitch
              lang={lang}
              onChange={setLang}
              ariaLabel={t.shell.langAria}
              labels={{ en: t.shell.langEn, zh: t.shell.langZh }}
            />
          </header>
          <main className="min-w-0 flex-1 overflow-auto bg-paper-100 px-4 py-6 md:px-6 lg:px-8">
            <div className="mx-auto w-full max-w-[1280px]">
              <Outlet />
            </div>
          </main>
        </div>
      </div>
    </MotionConfig>
  )
}
