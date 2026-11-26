import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/components/AppShell'
import { AccountPage } from '@/pages/Account'
import { ClaimPage } from '@/pages/Claim'
import { ContactsPage } from '@/pages/Contacts'
import { HomeRedirect } from '@/pages/HomeRedirect'
import { InboxDetailPage } from '@/pages/InboxDetail'
import { LoginPage } from '@/pages/Login'
import { MailboxesPage } from '@/pages/Mailboxes'
import { useAuthStore } from '@/store/auth'

function RequireAuth({ children }: { children: ReactNode }) {
  const token = useAuthStore((s) => s.token)
  if (!token) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/claim/:token" element={<ClaimPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<HomeRedirect />} />
        <Route path="mailboxes" element={<MailboxesPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="inboxes/:inboxId" element={<InboxDetailPage />} />
        <Route path="account" element={<AccountPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
