import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronDown, Pencil, Plus, Search, Trash2, Users } from 'lucide-react'
import { motion } from 'motion/react'
import { ModalShell } from '@/components/AgentConnectModal'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch } from '@/lib/api'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { humanizeError } from '@/lib/errors'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

type Group = {
  group_id: string
  name: string
  sort_order: number
  member_count: number
}

type Contact = {
  contact_id: string
  email: string
  display_name?: string | null
  note?: string
  source: string
  group_ids: string[]
  last_seen_at?: string
}

type ContactsResp = {
  count: number
  total: number
  ungrouped_count: number
  groups: Group[]
  contacts: Contact[]
}

type Filter = { kind: 'all' } | { kind: 'ungrouped' } | { kind: 'group'; groupId: string }

type ModalKind = 'contact' | 'group' | 'rename-group' | 'manage-groups' | null

function initialOf(c: Contact) {
  const s = (c.display_name || c.email || '?').trim()
  return s.slice(0, 1).toUpperCase()
}

export function ContactsPage() {
  const token = useAuthStore((s) => s.token)
  const [searchParams, setSearchParams] = useSearchParams()
  const [data, setData] = useState<ContactsResp | null>(null)
  const [filter, setFilter] = useState<Filter>({ kind: 'all' })
  const [q, setQ] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [groupMenuOpen, setGroupMenuOpen] = useState(false)

  const [modal, setModal] = useState<ModalKind>(null)
  const [editing, setEditing] = useState<Contact | null>(null)
  const [renameGroup, setRenameGroup] = useState<Group | null>(null)

  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [note, setNote] = useState('')
  const [selectedGroups, setSelectedGroups] = useState<string[]>([])
  const [groupName, setGroupName] = useState('')
  const [pendingDeleteContact, setPendingDeleteContact] = useState<Contact | null>(null)
  const [pendingDeleteGroup, setPendingDeleteGroup] = useState<Group | null>(null)
  const [deleting, setDeleting] = useState(false)

  const querySuffix = useMemo(() => {
    const params = new URLSearchParams()
    if (q.trim()) params.set('q', q.trim())
    if (filter.kind === 'ungrouped') params.set('ungrouped', 'true')
    if (filter.kind === 'group') params.set('group_id', filter.groupId)
    const s = params.toString()
    return s ? `?${s}` : ''
  }, [q, filter])

  const load = useCallback(async () => {
    if (!token) return
    const res = await apiFetch<ContactsResp>(
      `/v0/extensions/llmworld/owner/contacts${querySuffix}`,
      token,
    )
    setData(res)
  }, [token, querySuffix])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    setError(null)
    load().catch((err) => {
      if (!cancelled) setError(humanizeError(err, '加载失败'))
    })
    return () => {
      cancelled = true
    }
  }, [token, load])

  function openCreate() {
    setEditing(null)
    setEmail('')
    setDisplayName('')
    setNote('')
    setSelectedGroups(filter.kind === 'group' ? [filter.groupId] : [])
    setModal('contact')
    setError(null)
  }

  useEffect(() => {
    if (searchParams.get('new') === '1') {
      openCreate()
      searchParams.delete('new')
      setSearchParams(searchParams, { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams, setSearchParams])

  useEffect(() => {
    function onDocClick() {
      setGroupMenuOpen(false)
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [])

  function openEdit(c: Contact) {
    setEditing(c)
    setEmail(c.email)
    setDisplayName(c.display_name || '')
    setNote(c.note || '')
    setSelectedGroups([...(c.group_ids || [])])
    setModal('contact')
    setError(null)
  }

  function closeModal() {
    setModal(null)
    setEditing(null)
    setRenameGroup(null)
    setBusy(false)
  }

  function toggleGroup(id: string) {
    setSelectedGroups((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }

  function validateContactEmail(raw: string): string | null {
    const addr = raw.trim()
    if (!addr) return '请填写邮箱'
    const at = (addr.match(/@/g) || []).length
    if (at !== 1) return '邮箱格式不正确'
    const [local, domain] = addr.split('@')
    if (!local || !domain || !domain.includes('.')) return '邮箱格式不正确'
    if (domain.startsWith('.') || domain.endsWith('.') || domain.includes('..')) {
      return '邮箱格式不正确'
    }
    const d = domain.toLowerCase()
    if (
      ['example.com', 'example.org', 'example.net', 'localhost', 'test', 'invalid', 'local'].includes(
        d,
      ) ||
      /\.(example|invalid|localhost|test|local)$/i.test(d)
    ) {
      return '该域名是保留/测试域名，不能作为联系人'
    }
    return null
  }

  async function saveContact() {
    if (!token) return
    const formatErr = validateContactEmail(email)
    if (formatErr) {
      setError(formatErr)
      return
    }
    setBusy(true)
    setError(null)
    try {
      if (editing) {
        await apiFetch(
          `/v0/extensions/llmworld/owner/contacts/${encodeURIComponent(editing.contact_id)}`,
          token,
          {
            method: 'PATCH',
            body: JSON.stringify({
              email: email.trim(),
              display_name: displayName,
              note,
              group_ids: selectedGroups,
            }),
          },
        )
        setNotice('联系人已更新')
      } else {
        await apiFetch('/v0/extensions/llmworld/owner/contacts', token, {
          method: 'POST',
          body: JSON.stringify({
            email: email.trim(),
            display_name: displayName || undefined,
            note: note || undefined,
            group_ids: selectedGroups,
          }),
        })
        setNotice('联系人已添加')
      }
      closeModal()
      await load()
    } catch (err) {
      const payload = (
        err as {
          payload?: { message?: string; code?: string }
        }
      ).payload
      const code = payload?.code
      if (code === 'invalid_email_format') {
        setError(payload?.message || '邮箱格式不正确')
      } else if (code === 'email_domain_undeliverable') {
        setError(payload?.message || '该邮箱域名无法接收邮件，请检查是否拼写错误')
      } else if (code === 'reserved_email_domain') {
        setError(payload?.message || '该域名是保留/测试域名，不能作为联系人')
      } else if (
        code === 'platform_email_not_allowed' ||
        code === 'system_email_not_allowed'
      ) {
        setError(payload?.message || '不能添加该类型地址为联系人')
      } else if (code === 'contact_exists') {
        setError(payload?.message || '该联系人已存在')
      } else {
        setError(humanizeError(err, '保存失败'))
      }
      setBusy(false)
    }
  }

  async function confirmDeleteContact() {
    if (!token || !pendingDeleteContact) return
    setDeleting(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/contacts/${encodeURIComponent(pendingDeleteContact.contact_id)}`,
        token,
        { method: 'DELETE' },
      )
      setNotice('已删除')
      setPendingDeleteContact(null)
      await load()
    } catch (err) {
      setError(humanizeError(err, '删除失败'))
    } finally {
      setDeleting(false)
    }
  }

  async function createGroup() {
    if (!token) return
    const name = groupName.trim()
    if (!name) {
      setError('请填写分组名称')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const g = await apiFetch<Group>('/v0/extensions/llmworld/owner/contact-groups', token, {
        method: 'POST',
        body: JSON.stringify({ name }),
      })
      setNotice('分组已创建')
      closeModal()
      await load()
      setFilter({ kind: 'group', groupId: g.group_id })
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '创建失败'))
      setBusy(false)
    }
  }

  async function saveRenameGroup() {
    if (!token || !renameGroup) return
    const name = groupName.trim()
    if (!name) {
      setError('请填写分组名称')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/contact-groups/${encodeURIComponent(renameGroup.group_id)}`,
        token,
        { method: 'PATCH', body: JSON.stringify({ name }) },
      )
      setNotice('分组已重命名')
      setModal('manage-groups')
      setRenameGroup(null)
      setBusy(false)
      await load()
    } catch (err) {
      const payload = (err as { payload?: { message?: string } }).payload
      setError(payload?.message || (err instanceof Error ? err.message : '保存失败'))
      setBusy(false)
    }
  }

  async function confirmDeleteGroup() {
    if (!token || !pendingDeleteGroup) return
    const g = pendingDeleteGroup
    setDeleting(true)
    setError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/contact-groups/${encodeURIComponent(g.group_id)}`,
        token,
        { method: 'DELETE' },
      )
      if (filter.kind === 'group' && filter.groupId === g.group_id) {
        setFilter({ kind: 'all' })
      }
      setNotice('分组已删除')
      setPendingDeleteGroup(null)
      setModal(null)
      await load()
    } catch (err) {
      setError(humanizeError(err, '删除失败'))
    } finally {
      setDeleting(false)
    }
  }

  const groups = data?.groups || []
  const contacts = data?.contacts || []
  const groupNameById = useMemo(() => {
    const m = new Map<string, string>()
    for (const g of groups) m.set(g.group_id, g.name)
    return m
  }, [groups])

  const selectedGroupLabel =
    filter.kind === 'group'
      ? groupNameById.get(filter.groupId) || '分组'
      : null

  function chipClass(active: boolean) {
    return cn(
      'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[15px] transition-colors',
      active
        ? 'bg-[#1f1f1f] text-white'
        : 'bg-white text-[#3c424d] ring-1 ring-[#e8eaed] hover:bg-[#f7f8fa]',
    )
  }

  return (
    <div className="w-full space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-[24px] font-semibold tracking-tight text-[#1f1f1f]">联系人</h1>
          <p className="mt-1 text-sm text-[#8b919a]">
            账号共用通讯录 · 收发信自动收录 · 可手动维护
            {data ? ` · 共 ${data.total} 人` : ''}
          </p>
        </div>
        <Button variant="ink" onClick={openCreate}>
          <Plus className="h-4 w-4" />
          添加联系人
        </Button>
      </div>

      <div className="space-y-3">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8b919a]" />
          <Input
            className="bg-white pl-9"
            placeholder="搜索邮箱、名称、备注"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={chipClass(filter.kind === 'all')}
            onClick={() => setFilter({ kind: 'all' })}
          >
            全部
            <span
              className={cn(
                'tabular-nums text-[13px]',
                filter.kind === 'all' ? 'text-white/70' : 'text-[#8b919a]',
              )}
            >
              {data?.total ?? 0}
            </span>
          </button>
          <button
            type="button"
            className={chipClass(filter.kind === 'ungrouped')}
            onClick={() => setFilter({ kind: 'ungrouped' })}
          >
            未分组
            <span
              className={cn(
                'tabular-nums text-[13px]',
                filter.kind === 'ungrouped' ? 'text-white/70' : 'text-[#8b919a]',
              )}
            >
              {data?.ungrouped_count ?? 0}
            </span>
          </button>

          {/* Custom groups: one compact dropdown, not a long chip strip */}
          <div className="relative">
            <button
              type="button"
              className={chipClass(filter.kind === 'group')}
              onClick={(e) => {
                e.stopPropagation()
                setGroupMenuOpen((o) => !o)
              }}
            >
              {selectedGroupLabel || '分组'}
              {filter.kind === 'group' && selectedGroupLabel ? (
                <span className="tabular-nums text-[13px] text-white/70">
                  {groups.find((g) => g.group_id === filter.groupId)?.member_count ?? 0}
                </span>
              ) : groups.length > 0 ? (
                <span className="tabular-nums text-[13px] text-[#8b919a]">{groups.length}</span>
              ) : null}
              <ChevronDown className="h-3.5 w-3.5 opacity-70" />
            </button>
            {groupMenuOpen ? (
              <div
                className="absolute left-0 top-full z-20 mt-1 max-h-64 min-w-[200px] overflow-auto rounded-xl border border-[#e8eaed] bg-white py-1 shadow-lg"
                onClick={(e) => e.stopPropagation()}
              >
                {groups.length === 0 ? (
                  <p className="px-3 py-2 text-[15px] text-[#8b919a]">暂无自定义分组</p>
                ) : (
                  groups.map((g) => (
                    <button
                      key={g.group_id}
                      type="button"
                      className={cn(
                        'flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-[15px] hover:bg-[#f7f8fa]',
                        filter.kind === 'group' && filter.groupId === g.group_id
                          ? 'bg-[#f0f1f3] font-medium'
                          : '',
                      )}
                      onClick={() => {
                        setFilter({ kind: 'group', groupId: g.group_id })
                        setGroupMenuOpen(false)
                      }}
                    >
                      <span className="truncate">{g.name}</span>
                      <span className="tabular-nums text-[13px] text-[#8b919a]">
                        {g.member_count}
                      </span>
                    </button>
                  ))
                )}
                <div className="my-1 border-t border-[#ebecef]" />
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-[15px] text-[var(--color-primary)] hover:bg-[#f7f8fa]"
                  onClick={() => {
                    setGroupMenuOpen(false)
                    setGroupName('')
                    setModal('group')
                    setError(null)
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  新建分组
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-[15px] text-[#3c424d] hover:bg-[#f7f8fa]"
                  onClick={() => {
                    setGroupMenuOpen(false)
                    setModal('manage-groups')
                    setError(null)
                  }}
                >
                  管理分组
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {error && !modal && !pendingDeleteContact && !pendingDeleteGroup ? (
        <InlineError message={error} onRetry={() => load().catch((err) => setError(humanizeError(err)))} />
      ) : null}
      {notice ? (
        <p className="rounded-xl bg-[#ecfdf5] px-4 py-3 text-sm text-emerald-700">{notice}</p>
      ) : null}

      {!data ? (
        <PageSkeleton rows={3} />
      ) : contacts.length === 0 ? (
        <EmptyState
          icon={<Users className="h-6 w-6" />}
          title="暂无联系人"
          description="收发信会自动收录；也可以手动添加常用地址。"
          action={
            <Button variant="outline" size="sm" onClick={openCreate}>
              <Plus className="h-3.5 w-3.5" />
              添加联系人
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {contacts.map((c, i) => {
            const labels = (c.group_ids || [])
              .map((id) => groupNameById.get(id))
              .filter(Boolean) as string[]
            return (
              <motion.div
                key={c.contact_id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(i, 8) * 0.03 }}
              >
                <Card className="border-[#e8eaed] shadow-none">
                  <CardContent className="flex flex-wrap items-start gap-4 p-5 md:p-6">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#eef4ff] text-sm font-semibold text-[var(--color-primary)]">
                      {initialOf(c)}
                    </div>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[16px] font-semibold text-[#1f1f1f]">
                          {c.display_name || c.email}
                        </span>
                        <span className="rounded-md bg-[#f0f1f3] px-1.5 py-0.5 text-[13px] text-[#6b7280]">
                          {c.source === 'manual' ? '手动' : '自动'}
                        </span>
                      </div>
                      {c.display_name ? (
                        <div className="font-mono text-[15px] text-[#5c6675]">{c.email}</div>
                      ) : null}
                      {c.note ? (
                        <div className="text-[15px] text-[#8b919a]">{c.note}</div>
                      ) : null}
                      <div className="flex flex-wrap items-center gap-2 pt-0.5">
                        {labels.length > 0 ? (
                          labels.map((name) => (
                            <span
                              key={name}
                              className="rounded-full bg-[#f0f1f3] px-2 py-0.5 text-[13px] text-[#5c6675]"
                            >
                              {name}
                            </span>
                          ))
                        ) : (
                          <span className="text-[13px] text-[#b0b5bd]">未分组</span>
                        )}
                        {c.last_seen_at ? (
                          <span className="text-[13px] text-[#b0b5bd]">
                            最近 {formatRelativeTime(c.last_seen_at)}
                          </span>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-3 text-[15px]">
                      <button
                        type="button"
                        className="text-[var(--color-primary)] hover:underline"
                        onClick={() => openEdit(c)}
                      >
                        编辑
                      </button>
                      <button
                        type="button"
                        className="text-[#8b919a] hover:text-[var(--color-destructive)] hover:underline"
                        onClick={() => setPendingDeleteContact(c)}
                      >
                        删除
                      </button>
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            )
          })}
        </div>
      )}

      {modal === 'contact' ? (
        <ModalShell
          title={editing ? '编辑联系人' : '添加联系人'}
          desc="账号下所有邮箱共用此联系人"
          onClose={closeModal}
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <div className="space-y-3">
            <div>
              <Label htmlFor="ct-email">邮箱</Label>
              <Input
                id="ct-email"
                className="mt-1.5 font-mono"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ct-name">名称</Label>
              <Input
                id="ct-name"
                className="mt-1.5"
                value={displayName}
                maxLength={64}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="ct-note">备注</Label>
              <textarea
                id="ct-note"
                className="mt-1.5 min-h-[72px] w-full rounded-lg border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[#1f1f1f]"
                value={note}
                maxLength={200}
                onChange={(e) => setNote(e.target.value)}
              />
              <div className="mt-0.5 text-right text-xs text-[#8b919a]">{note.length}/200</div>
            </div>
            {groups.length > 0 ? (
              <div>
                <div className="mb-1.5 text-sm font-medium">分组</div>
                <div className="flex flex-wrap gap-2">
                  {groups.map((g) => {
                    const on = selectedGroups.includes(g.group_id)
                    return (
                      <button
                        key={g.group_id}
                        type="button"
                        onClick={() => toggleGroup(g.group_id)}
                        className={cn(
                          'rounded-full px-3 py-1 text-xs transition-colors',
                          on
                            ? 'bg-[#1f1f1f] text-white'
                            : 'bg-[#f0f1f3] text-[#3c424d] hover:bg-[#e4e6ea]',
                        )}
                      >
                        {g.name}
                      </button>
                    )
                  })}
                </div>
              </div>
            ) : null}
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={saveContact} disabled={busy}>
              {busy ? '保存中…' : '保存'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'group' ? (
        <ModalShell title="新建分组" onClose={closeModal}>
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <Label htmlFor="g-name">分组名称</Label>
          <Input
            id="g-name"
            className="mt-1.5"
            value={groupName}
            maxLength={40}
            onChange={(e) => setGroupName(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={createGroup} disabled={busy}>
              {busy ? '创建中…' : '创建'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'rename-group' && renameGroup ? (
        <ModalShell title="重命名分组" onClose={closeModal}>
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          <Label htmlFor="g-rename">分组名称</Label>
          <Input
            id="g-rename"
            className="mt-1.5"
            value={groupName}
            maxLength={40}
            onChange={(e) => setGroupName(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              取消
            </Button>
            <Button variant="ink" onClick={saveRenameGroup} disabled={busy}>
              {busy ? '保存中…' : '保存'}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'manage-groups' ? (
        <ModalShell
          title="管理分组"
          desc="重命名或删除分组；删除后联系人回到未分组"
          onClose={closeModal}
          wide
        >
          {error ? (
            <p className="mb-3 text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
          {groups.length === 0 ? (
            <p className="py-6 text-center text-sm text-[#8b919a]">暂无自定义分组</p>
          ) : (
            <ul className="divide-y divide-[#f0f1f3]">
              {groups.map((g) => (
                <li
                  key={g.group_id}
                  className="flex items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="truncate text-[16px] font-medium text-[#1f1f1f]">
                      {g.name}
                    </div>
                    <div className="text-[14px] text-[#8b919a]">{g.member_count} 人</div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3 text-[15px]">
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 text-[var(--color-primary)] hover:underline"
                      onClick={() => {
                        setRenameGroup(g)
                        setGroupName(g.name)
                        setModal('rename-group')
                        setError(null)
                      }}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      重命名
                    </button>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 text-[#8b919a] hover:text-[var(--color-destructive)] hover:underline"
                      onClick={() => setPendingDeleteGroup(g)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      删除
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-4 flex justify-between gap-2">
            <Button
              variant="outline"
              onClick={() => {
                setGroupName('')
                setModal('group')
                setError(null)
              }}
            >
              <Plus className="h-4 w-4" />
              新建分组
            </Button>
            <Button variant="ink" onClick={closeModal}>
              完成
            </Button>
          </div>
        </ModalShell>
      ) : null}

      <ConfirmDialog
        open={Boolean(pendingDeleteContact)}
        destructive
        busy={deleting}
        title="删除联系人"
        description={`确定删除 ${pendingDeleteContact?.email || ''}？`}
        confirmLabel="删除"
        onClose={() => setPendingDeleteContact(null)}
        onConfirm={() => void confirmDeleteContact()}
      />
      <ConfirmDialog
        open={Boolean(pendingDeleteGroup)}
        destructive
        busy={deleting}
        title="删除分组"
        description={`删除分组「${pendingDeleteGroup?.name || ''}」？联系人会回到未分组。`}
        confirmLabel="删除"
        onClose={() => setPendingDeleteGroup(null)}
        onConfirm={() => void confirmDeleteGroup()}
      />
    </div>
  )
}
