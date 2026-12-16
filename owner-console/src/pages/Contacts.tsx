import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Check,
  ChevronDown,
  Download,
  MoreHorizontal,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
  Users,
} from 'lucide-react'
import { ModalShell } from '@/components/AgentConnectModal'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { apiFetch } from '@/lib/api'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { PageHeader } from '@/components/PageHeader'
import { toast } from '@/components/Toast'
import { fill, useConsoleCopy, type ConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { humanizeError } from '@/lib/errors'
import { formatRelativeTime, formatZonedTitle } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

/** Stable module-level components — defining these inside ContactsPage remounts
 *  inputs on every keystroke (BUG-002). */
function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="block">
      <span className="text-[13px] font-medium text-text-3">{label}</span>
      {hint ? (
        <span className="mt-0.5 block text-[12px] leading-snug text-text-4">{hint}</span>
      ) : null}
      <div className="mt-1.5">{children}</div>
    </label>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-paper-50 p-4 sm:p-5">
      <h3 className="mb-3.5 text-[13px] font-semibold tracking-tight text-text-1">{title}</h3>
      {children}
    </section>
  )
}

type Group = {
  group_id: string
  name: string
  sort_order: number
  member_count: number
}

type Handle = {
  handle_id: string
  type: string
  value: string
  label: string
  is_primary: boolean
}

type Contact = {
  contact_id: string
  email: string
  display_name?: string | null
  given_name?: string | null
  family_name?: string | null
  nickname?: string | null
  organization?: string | null
  department?: string | null
  job_title?: string | null
  relation?: string | null
  note?: string
  agent_context?: string
  preferred_locale?: string | null
  timezone?: string | null
  formality?: string
  starred?: boolean
  do_not_contact?: boolean
  source: string
  handles: Handle[]
  group_ids: string[]
  tag_ids: string[]
  message_count?: number
  last_seen_at?: string
}

type EmailDraft = { value: string; label: string; is_primary: boolean }

type ContactsResp = {
  count: number
  total: number
  max_contacts?: number
  ungrouped_count: number
  starred_count?: number
  groups: Group[]
  contacts: Contact[]
}

const DEFAULT_MAX_CONTACTS = 1000
/** API list endpoint has no limit/offset; page the loaded list. */
const PAGE_SIZE = 50

type Filter =
  | { kind: 'all' }
  | { kind: 'ungrouped' }
  | { kind: 'group'; groupId: string }

type ModalKind =
  | 'contact'
  | 'group'
  | 'rename-group'
  | 'manage-groups'
  | 'merge'
  | null

function initialOf(c: Contact) {
  const s = (c.display_name || c.email || '?').trim()
  return s.slice(0, 1).toUpperCase()
}

function validateContactEmail(raw: string, copy: ConsoleCopy): string | null {
  const addr = raw.trim()
  if (!addr) return copy.contacts.emailRequired
  const at = (addr.match(/@/g) || []).length
  if (at !== 1) return copy.contacts.emailInvalid
  const [local, domain] = addr.split('@')
  if (!local || !domain || !domain.includes('.')) return copy.contacts.emailInvalid
  if (domain.startsWith('.') || domain.endsWith('.') || domain.includes('..')) {
    return copy.contacts.emailInvalid
  }
  const d = domain.toLowerCase()
  if (
    ['example.com', 'example.org', 'example.net', 'localhost', 'test', 'invalid', 'local'].includes(
      d,
    ) ||
    /\.(example|invalid|localhost|test|local)$/i.test(d)
  ) {
    return copy.contacts.reservedDomain
  }
  return null
}

function sourceLabel(source: string, t: ConsoleCopy['contacts']) {
  if (source === 'manual' || source === 'user') return t.sourceManual
  if (source === 'merged' || source === 'merge') return t.sourceMerged
  if (source === 'import' || source === 'csv') return t.sourceImport
  if (source === 'auto' || source === 'agent' || source === 'inbound' || source === 'outbound') {
    return t.sourceAuto
  }
  return t.sourceAuto
}

/** Hide the address line when the display name is the address itself. */
function contactHeading(c: Contact): { title: string; emailLine: string | null } {
  const email = (c.email || '').trim()
  const name = (c.display_name || '').trim()
  const emailKey = email.toLowerCase()
  const nameKey = name.toLowerCase()
  const nameIsEmail =
    !name || nameKey === emailKey || nameKey === `<${emailKey}>` || nameKey === `"${emailKey}"`
  if (nameIsEmail) return { title: email || name || '—', emailLine: null }
  return { title: name, emailLine: email || null }
}

const emptyForm = () => ({
  emails: [{ value: '', label: 'work', is_primary: true }] as EmailDraft[],
  displayName: '',
  organization: '',
  department: '',
  jobTitle: '',
  relation: '',
  note: '',
  selectedGroup: '' as string,
})

export function ContactsPage({
  inboxId,
  embedded = false,
}: {
  inboxId?: string
  embedded?: boolean
} = {}) {
  const token = useAuthStore((s) => s.token)
  const t = useConsoleCopy()
  const { lang } = useLang()
  const [searchParams, setSearchParams] = useSearchParams()
  const [data, setData] = useState<ContactsResp | null>(null)
  const [filter, setFilter] = useState<Filter>({ kind: 'all' })
  const [qInput, setQInput] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const [dialogError, setDialogError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [groupMenuOpen, setGroupMenuOpen] = useState(false)
  const [groupMenuQuery, setGroupMenuQuery] = useState('')
  const [moreMenuOpen, setMoreMenuOpen] = useState(false)
  const [groupPickerOpen, setGroupPickerOpen] = useState(false)
  const [groupPickerQuery, setGroupPickerQuery] = useState('')
  const [creatingGroupInline, setCreatingGroupInline] = useState(false)
  const importRef = useRef<HTMLInputElement>(null)

  const [modal, setModal] = useState<ModalKind>(null)
  const [editing, setEditing] = useState<Contact | null>(null)
  const [renameGroup, setRenameGroup] = useState<Group | null>(null)
  const [form, setForm] = useState(emptyForm)
  const [groupName, setGroupName] = useState('')
  const [mergeKeepId, setMergeKeepId] = useState('')
  const [mergeOtherId, setMergeOtherId] = useState('')
  const [pendingDeleteContact, setPendingDeleteContact] = useState<Contact | null>(null)
  const [pendingDeleteGroup, setPendingDeleteGroup] = useState<Group | null>(null)
  const [deleting, setDeleting] = useState(false)

  const scopedInboxId = (inboxId || '').trim()

  const withInbox = useCallback(
    (path: string, extra?: Record<string, string>) => {
      const params = new URLSearchParams(extra)
      if (scopedInboxId) params.set('inbox_id', scopedInboxId)
      const s = params.toString()
      return s ? `${path}?${s}` : path
    },
    [scopedInboxId],
  )

  const querySuffix = useMemo(() => {
    const params = new URLSearchParams()
    if (scopedInboxId) params.set('inbox_id', scopedInboxId)
    if (q.trim()) params.set('q', q.trim())
    if (filter.kind === 'ungrouped') params.set('ungrouped', 'true')
    if (filter.kind === 'group') params.set('group_id', filter.groupId)
    const s = params.toString()
    return s ? `?${s}` : ''
  }, [q, filter, scopedInboxId])

  useEffect(() => {
    setPage(0)
  }, [querySuffix])

  useEffect(() => {
    const handle = window.setTimeout(() => setQ(qInput.trim()), 300)
    return () => window.clearTimeout(handle)
  }, [qInput])

  const load = useCallback(
    async (signal?: AbortSignal) => {
      if (!token || !scopedInboxId) return
      const res = await apiFetch<ContactsResp>(
        `/v0/extensions/llmworld/owner/contacts${querySuffix}`,
        token,
        signal ? { signal } : {},
      )
      setData(res)
    },
    [token, querySuffix, scopedInboxId],
  )

  useEffect(() => {
    if (!token || !scopedInboxId) return
    const ac = new AbortController()
    setError(null)
    load(ac.signal).catch((err) => {
      if (ac.signal.aborted) return
      if ((err as { name?: string }).name === 'AbortError') return
      setError(humanizeError(err, t.common.loadFailed))
    })
    return () => ac.abort()
  }, [token, scopedInboxId, load, t.common.loadFailed])

  function openCreate() {
    setEditing(null)
    const base = emptyForm()
    if (filter.kind === 'group') base.selectedGroup = filter.groupId
    setForm(base)
    setGroupPickerOpen(false)
    setGroupPickerQuery('')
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
      setMoreMenuOpen(false)
      setGroupPickerOpen(false)
      setCreatingGroupInline(false)
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [])

  function openEdit(c: Contact) {
    setEditing(c)
    const emails: EmailDraft[] =
      (c.handles || [])
        .filter((h) => h.type === 'email')
        .map((h) => ({
          value: h.value,
          label: h.label || 'work',
          is_primary: Boolean(h.is_primary),
        })) || []
    if (emails.length === 0 && c.email) {
      emails.push({ value: c.email, label: 'work', is_primary: true })
    }
    if (!emails.some((e) => e.is_primary) && emails[0]) emails[0].is_primary = true
    setForm({
      emails,
      displayName: c.display_name || '',
      organization: c.organization || '',
      department: c.department || '',
      jobTitle: c.job_title || '',
      relation: c.relation || '',
      note: c.note || c.agent_context || '',
      selectedGroup: (c.group_ids || [])[0] || '',
    })
    setGroupPickerOpen(false)
    setGroupPickerQuery('')
    setModal('contact')
    setError(null)
  }

  function closeModal() {
    setModal(null)
    setEditing(null)
    setRenameGroup(null)
    setBusy(false)
    setGroupPickerOpen(false)
    setGroupPickerQuery('')
  }

  function patchForm<K extends keyof ReturnType<typeof emptyForm>>(
    key: K,
    value: ReturnType<typeof emptyForm>[K],
  ) {
    setForm((prev) => ({ ...prev, [key]: value }))
    if (error) setError(null)
  }

  function updateEmail(i: number, patch: Partial<EmailDraft>) {
    setForm((prev) => {
      const emails = prev.emails.map((e, idx) => (idx === i ? { ...e, ...patch } : e))
      if (patch.is_primary) {
        for (let j = 0; j < emails.length; j++) emails[j].is_primary = j === i
      }
      return { ...prev, emails }
    })
    if (error) setError(null)
  }

  async function saveContact() {
    if (!token) return
    for (const e of form.emails) {
      const formatErr = validateContactEmail(e.value, t)
      if (formatErr) {
        setError(formatErr)
        return
      }
    }
    if (!form.emails.some((e) => e.is_primary)) {
      form.emails[0].is_primary = true
    }
    setBusy(true)
    setError(null)
    const body = {
      emails: form.emails.map((e) => ({
        value: e.value.trim(),
        label: e.label,
        is_primary: e.is_primary,
      })),
      display_name: form.displayName || null,
      organization: form.organization || null,
      department: form.department || null,
      job_title: form.jobTitle || null,
      relation: form.relation || null,
      note: form.note || null,
      group_ids: form.selectedGroup ? [form.selectedGroup] : [],
    }
    try {
      if (editing) {
        await apiFetch(
          withInbox(
            `/v0/extensions/llmworld/owner/contacts/${encodeURIComponent(editing.contact_id)}`,
          ),
          token,
          { method: 'PATCH', body: JSON.stringify(body) },
        )
        toast(t.contacts.updated)
      } else {
        await apiFetch(withInbox('/v0/extensions/llmworld/owner/contacts'), token, {
          method: 'POST',
          body: JSON.stringify(body),
        })
        toast(t.contacts.added)
      }
      closeModal()
      await load()
    } catch (err) {
      const payload = (err as { payload?: { message?: string; code?: string } }).payload
      const code = payload?.code
      if (code === 'invalid_email_format') setError(payload?.message || t.contacts.emailInvalid)
      else if (code === 'email_domain_undeliverable')
        setError(payload?.message || t.contacts.undeliverable)
      else if (code === 'reserved_email_domain')
        setError(payload?.message || t.contacts.reservedDomain)
      else if (code === 'platform_email_not_allowed' || code === 'system_email_not_allowed')
        setError(payload?.message || t.contacts.platformNotAllowed)
      else if (code === 'contact_exists') setError(payload?.message || t.contacts.contactExists)
      else setError(humanizeError(err, t.common.saveFailed))
      setBusy(false)
    }
  }

  async function confirmDeleteContact() {
    if (!token || !pendingDeleteContact) return
    setDeleting(true)
    setDialogError(null)
    try {
      await apiFetch(
        withInbox(
          `/v0/extensions/llmworld/owner/contacts/${encodeURIComponent(pendingDeleteContact.contact_id)}`,
        ),
        token,
        { method: 'DELETE' },
      )
      toast(t.contacts.deleted)
      setPendingDeleteContact(null)
      await load()
    } catch (err) {
      setDialogError(humanizeError(err, t.common.deleteFailed))
    } finally {
      setDeleting(false)
    }
  }

  async function createGroup(opts?: { assignToForm?: boolean; keepContactModal?: boolean }) {
    if (!token) return
    if (!groupName.trim()) {
      setError(t.contacts.groupNameRequired)
      return
    }
    setBusy(true)
    setError(null)
    try {
      const g = await apiFetch<Group>(
        withInbox('/v0/extensions/llmworld/owner/contact-groups'),
        token,
        {
          method: 'POST',
          body: JSON.stringify({ name: groupName.trim() }),
        },
      )
      toast(t.contacts.groupCreated)
      if (opts?.assignToForm) {
        patchForm('selectedGroup', g.group_id)
      }
      if (opts?.keepContactModal) {
        setCreatingGroupInline(false)
        setGroupPickerOpen(false)
        setGroupPickerQuery('')
        setGroupName('')
        setBusy(false)
        await load()
        return
      }
      closeModal()
      await load()
      setFilter({ kind: 'group', groupId: g.group_id })
    } catch (err) {
      const code = (err as { payload?: { code?: string } })?.payload?.code
      setError(
        code === 'group_name_exists'
          ? t.contacts.groupNameExists
          : humanizeError(err, t.common.createFailed),
      )
      setBusy(false)
    }
  }

  async function saveRenameGroup() {
    if (!token || !renameGroup) return
    if (!groupName.trim()) {
      setError(t.contacts.groupNameRequired)
      return
    }
    setBusy(true)
    setError(null)
    try {
      await apiFetch(
        withInbox(
          `/v0/extensions/llmworld/owner/contact-groups/${encodeURIComponent(renameGroup.group_id)}`,
        ),
        token,
        { method: 'PATCH', body: JSON.stringify({ name: groupName.trim() }) },
      )
      toast(t.contacts.groupRenamed)
      closeModal()
      await load()
    } catch (err) {
      const code = (err as { payload?: { code?: string } })?.payload?.code
      setError(
        code === 'group_name_exists'
          ? t.contacts.groupNameExists
          : humanizeError(err, t.common.saveFailed),
      )
      setBusy(false)
    }
  }

  async function confirmDeleteGroup() {
    if (!token || !pendingDeleteGroup) return
    setDeleting(true)
    setDialogError(null)
    try {
      await apiFetch(
        withInbox(
          `/v0/extensions/llmworld/owner/contact-groups/${encodeURIComponent(pendingDeleteGroup.group_id)}`,
        ),
        token,
        { method: 'DELETE' },
      )
      toast(t.contacts.groupDeleted)
      setPendingDeleteGroup(null)
      if (filter.kind === 'group' && filter.groupId === pendingDeleteGroup.group_id) {
        setFilter({ kind: 'all' })
      }
      await load()
    } catch (err) {
      setDialogError(humanizeError(err, t.common.deleteFailed))
    } finally {
      setDeleting(false)
    }
  }

  async function exportCsv() {
    if (!token) return
    try {
      const res = await fetch(withInbox('/v0/extensions/llmworld/owner/contacts/export.csv'), {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!res.ok) throw new Error('export failed')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'contacts.csv'
      a.click()
      URL.revokeObjectURL(url)
      toast(t.contacts.exported)
    } catch (err) {
      toast(humanizeError(err, t.common.loadFailed), 'error')
    }
  }

  async function onImportFile(file: File) {
    if (!token) return
    const fd = new FormData()
    fd.append('file', file)
    try {
      const json = await apiFetch<{
        created: number
        updated: number
        skipped: number
      }>(withInbox('/v0/extensions/llmworld/owner/contacts/import'), token, {
        method: 'POST',
        body: fd,
      })
      toast(
        fill(t.contacts.imported, {
          created: json.created ?? 0,
          updated: json.updated ?? 0,
          skipped: json.skipped ?? 0,
        }),
      )
      await load()
    } catch (err) {
      toast(humanizeError(err, t.common.saveFailed), 'error')
    }
  }

  async function runMerge() {
    if (!token || !mergeKeepId || !mergeOtherId || mergeKeepId === mergeOtherId) return
    setBusy(true)
    setError(null)
    try {
      await apiFetch(withInbox('/v0/extensions/llmworld/owner/contacts/merge'), token, {
        method: 'POST',
        body: JSON.stringify({ keep_id: mergeKeepId, merge_id: mergeOtherId }),
      })
      toast(t.contacts.merged)
      closeModal()
      await load()
    } catch (err) {
      setError(humanizeError(err, t.common.saveFailed))
      setBusy(false)
    }
  }

  const groups = data?.groups || []
  const contacts = data?.contacts || []
  const pageCount = Math.max(1, Math.ceil(contacts.length / PAGE_SIZE))
  const pageIndex = Math.min(page, pageCount - 1)
  const visibleContacts = contacts.slice(
    pageIndex * PAGE_SIZE,
    pageIndex * PAGE_SIZE + PAGE_SIZE,
  )
  const maxContacts = data?.max_contacts ?? DEFAULT_MAX_CONTACTS
  const groupNameById = useMemo(() => {
    const m = new Map<string, string>()
    for (const g of groups) m.set(g.group_id, g.name)
    return m
  }, [groups])

  const GROUP_CHIP_LIMIT = 5
  // Filter bar only surfaces groups that have people (plus the active selection).
  const filterableGroups = useMemo(() => {
    const selectedId = filter.kind === 'group' ? filter.groupId : null
    const withPeople = groups
      .filter((g) => g.member_count > 0 || g.group_id === selectedId)
      .sort((a, b) => b.member_count - a.member_count || a.name.localeCompare(b.name, lang))
    return withPeople
  }, [groups, filter, lang])
  const visibleGroupChips = filterableGroups.slice(0, GROUP_CHIP_LIMIT)
  const overflowGroups = filterableGroups.slice(GROUP_CHIP_LIMIT)
  const selectedOverflowGroup =
    filter.kind === 'group' && !visibleGroupChips.some((g) => g.group_id === filter.groupId)
      ? filterableGroups.find((g) => g.group_id === filter.groupId) || null
      : null

  const filteredPickerGroups = useMemo(() => {
    const needle = groupPickerQuery.trim().toLowerCase()
    if (!needle) return groups
    return groups.filter((g) => g.name.toLowerCase().includes(needle))
  }, [groups, groupPickerQuery])

  const filteredMenuGroups = useMemo(() => {
    const needle = groupMenuQuery.trim().toLowerCase()
    const pool = overflowGroups
    if (!needle) return pool
    return pool.filter((g) => g.name.toLowerCase().includes(needle))
  }, [overflowGroups, groupMenuQuery])

  function chipClass(active: boolean) {
    return cn(
      'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm transition-colors',
      active
        ? 'bg-action text-white'
        : 'bg-white text-text-2 ring-1 ring-line hover:bg-paper-100',
    )
  }

  const fieldInputClass =
    'h-11 rounded-lg border-line-strong bg-white shadow-none focus-visible:border-action focus-visible:ring-2 focus-visible:ring-action/15'

  if (!scopedInboxId) {
    return (
      <EmptyState
        icon={<Users className="h-6 w-6" />}
        title={t.contacts.title}
        description={t.contacts.subtitle}
      />
    )
  }

  return (
    <div className={cn('w-full', embedded ? 'space-y-4' : 'space-y-5')}>
      <PageHeader
        title={embedded ? undefined : t.contacts.title}
        description={
          embedded
            ? `${t.contacts.subtitle} · ${fill(t.contacts.subtitleMeta, {
                n: data?.total ?? 0,
                max: maxContacts,
              })}`
            : fill(t.contacts.subtitleMeta, {
                n: data?.total ?? 0,
                max: maxContacts,
              })
        }
        actions={
          <>
        <div className="flex flex-wrap items-center gap-1.5">
          <input
            ref={importRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) void onImportFile(f)
              e.target.value = ''
            }}
          />
          <Button
            variant="ink"
            onClick={openCreate}
            disabled={Boolean(data && data.total >= maxContacts)}
            title={
              data && data.total >= maxContacts
                ? fill(t.contacts.contactLimitReached, { max: maxContacts })
                : undefined
            }
          >
            <Plus className="h-4 w-4" />
            {t.contacts.addContact}
          </Button>
          <div className="relative">
            <button
              type="button"
              className="inline-flex h-10 w-10 items-center justify-center rounded-xl text-text-3 transition-colors hover:bg-paper-200 hover:text-text-1"
              aria-label={t.contacts.moreActions}
              onClick={(e) => {
                e.stopPropagation()
                setMoreMenuOpen((o) => !o)
                setGroupMenuOpen(false)
              }}
            >
              <MoreHorizontal className="h-5 w-5" />
            </button>
            {moreMenuOpen ? (
              <div
                className="absolute right-0 top-full z-20 mt-1 min-w-[160px] overflow-hidden rounded-xl border border-line bg-white py-1 shadow-lg"
                onClick={(e) => e.stopPropagation()}
              >
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper-100"
                  onClick={() => {
                    setMoreMenuOpen(false)
                    void exportCsv()
                  }}
                >
                  <Download className="h-3.5 w-3.5 text-text-3" />
                  {t.contacts.exportCsv}
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper-100"
                  onClick={() => {
                    setMoreMenuOpen(false)
                    importRef.current?.click()
                  }}
                >
                  <Upload className="h-3.5 w-3.5 text-text-3" />
                  {t.contacts.importCsv}
                </button>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper-100 disabled:opacity-40"
                  disabled={contacts.length < 2}
                  onClick={() => {
                    if (contacts.length < 2) return
                    setMoreMenuOpen(false)
                    setMergeKeepId(contacts[0]?.contact_id || '')
                    setMergeOtherId(contacts[1]?.contact_id || '')
                    setModal('merge')
                    setError(null)
                  }}
                >
                  {t.contacts.mergeContact}
                </button>
              </div>
            ) : null}
          </div>
        </div>
          </>
        }
      />

      <div className="space-y-3">
        <div className="relative w-full max-w-xl">
          <label htmlFor="contact-search" className="sr-only">
            {t.contacts.searchPlaceholder}
          </label>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-3" />
          <Input
            id="contact-search"
            name="q"
            className="bg-white pl-9"
            placeholder={t.contacts.searchPlaceholder}
            value={qInput}
            onChange={(e) => setQInput(e.target.value)}
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-pressed={filter.kind === 'all'}
            className={chipClass(filter.kind === 'all')}
            onClick={() => setFilter({ kind: 'all' })}
          >
            {t.contacts.all}
            <span className="tabular-nums text-[13px] opacity-70">{data?.total ?? 0}</span>
          </button>

          {visibleGroupChips.map((g) => (
            <button
              key={g.group_id}
              type="button"
              aria-pressed={filter.kind === 'group' && filter.groupId === g.group_id}
              className={chipClass(filter.kind === 'group' && filter.groupId === g.group_id)}
              onClick={() => setFilter({ kind: 'group', groupId: g.group_id })}
            >
              {g.name}
              <span className="tabular-nums text-[13px] opacity-70">{g.member_count}</span>
            </button>
          ))}

          {selectedOverflowGroup ? (
            <button
              type="button"
              className={chipClass(true)}
              onClick={() =>
                setFilter({ kind: 'group', groupId: selectedOverflowGroup.group_id })
              }
            >
              {selectedOverflowGroup.name}
              <span className="tabular-nums text-[13px] opacity-70">
                {selectedOverflowGroup.member_count}
              </span>
            </button>
          ) : null}

          {overflowGroups.length > 0 ? (
            <div className="relative">
              <button
                type="button"
                className={chipClass(
                  Boolean(
                    filter.kind === 'group' &&
                      overflowGroups.some((g) => g.group_id === filter.groupId),
                  ),
                )}
                onClick={(e) => {
                  e.stopPropagation()
                  setGroupMenuOpen((o) => !o)
                  setGroupMenuQuery('')
                  setMoreMenuOpen(false)
                }}
              >
                {t.contacts.moreGroups}
                <ChevronDown className="h-3.5 w-3.5 opacity-70" />
              </button>
              {groupMenuOpen ? (
                <div
                  className="absolute left-0 top-full z-20 mt-1 flex w-[220px] flex-col overflow-hidden rounded-xl border border-line bg-white shadow-lg"
                  onClick={(e) => e.stopPropagation()}
                >
                  {overflowGroups.length > 6 ? (
                    <div className="border-b border-line p-2">
                      <div className="relative">
                        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-3" />
                        <Input
                          autoFocus
                          className="h-8 rounded-lg border-line pl-8 text-[13px] shadow-none"
                          placeholder={t.contacts.groupSearchPlaceholder}
                          value={groupMenuQuery}
                          onChange={(e) => setGroupMenuQuery(e.target.value)}
                        />
                      </div>
                    </div>
                  ) : null}
                  <div className="max-h-52 overflow-y-auto py-1">
                    {filteredMenuGroups.length === 0 ? (
                      <p className="px-3 py-2 text-sm text-text-3">
                        {t.contacts.noMatchingGroups}
                      </p>
                    ) : (
                      filteredMenuGroups.map((g) => (
                        <button
                          key={g.group_id}
                          type="button"
                          className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-paper-100"
                          onClick={() => {
                            setFilter({ kind: 'group', groupId: g.group_id })
                            setGroupMenuOpen(false)
                          }}
                        >
                          <span className="truncate">{g.name}</span>
                          <span className="tabular-nums text-[13px] text-text-3">
                            {g.member_count}
                          </span>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}

          {(data?.ungrouped_count ?? 0) > 0 ? (
            <button
              type="button"
              aria-pressed={filter.kind === 'ungrouped'}
              className={chipClass(filter.kind === 'ungrouped')}
              onClick={() => setFilter({ kind: 'ungrouped' })}
            >
              {t.contacts.ungrouped}
              <span className="tabular-nums text-[13px] opacity-70">
                {data?.ungrouped_count ?? 0}
              </span>
            </button>
          ) : null}

          <button
            type="button"
            className="ml-auto text-[14px] text-text-3 hover:text-text-1 hover:underline"
            onClick={() => {
              setModal('manage-groups')
              setError(null)
            }}
          >
            {t.contacts.manageGroups}
          </button>
        </div>
      </div>

      {error && !modal && !pendingDeleteContact && !pendingDeleteGroup ? (
        <InlineError
          message={error}
          onRetry={() => load().catch((err) => setError(humanizeError(err)))}
        />
      ) : null}

      {!data ? (
        <PageSkeleton rows={3} />
      ) : contacts.length === 0 ? (
        <EmptyState
          icon={<Users className="h-6 w-6" />}
          title={t.contacts.emptyTitle}
          description={t.contacts.emptyDesc}
          action={
            <Button variant="outline" size="sm" onClick={openCreate}>
              <Plus className="h-3.5 w-3.5" />
              {t.contacts.addContact}
            </Button>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-line bg-white">
          <ul>
            {visibleContacts.map((c) => {
              const groupLabel = (c.group_ids || [])
                .map((id) => groupNameById.get(id))
                .find(Boolean) as string | undefined
              const workLine = [c.organization, c.job_title].filter(Boolean).join(' · ')
              const { title, emailLine } = contactHeading(c)
              const meta = [
                workLine,
                groupLabel,
                c.message_count ? fill(t.contacts.messagesCount, { n: c.message_count }) : '',
                c.last_seen_at
                  ? fill(t.contacts.lastSeen, {
                      t: formatRelativeTime(c.last_seen_at, lang),
                    })
                  : '',
              ]
                .filter(Boolean)
                .join(' · ')
              return (
                <li
                  key={c.contact_id}
                  className="flex min-h-14 items-center gap-3 border-b border-line px-3 py-1.5 last:border-b-0 hover:bg-paper-100"
                >
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-paper-200 text-[13px] font-semibold text-text-2">
                    {initialOf(c)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="truncate text-sm font-medium leading-5 text-text-1">
                        {title}
                      </span>
                      <span className="shrink-0 rounded bg-paper-200 px-1.5 text-[12px] font-medium leading-5 text-text-2">
                        {sourceLabel(c.source, t.contacts)}
                      </span>
                    </div>
                    {emailLine || meta ? (
                      <div
                        className="truncate text-[12px] leading-4 text-text-3"
                        title={
                          c.last_seen_at ? formatZonedTitle(c.last_seen_at, lang) : undefined
                        }
                      >
                        {emailLine ? (
                          <span className="font-mono text-text-2">{emailLine}</span>
                        ) : null}
                        {emailLine && meta ? <span> · </span> : null}
                        {meta || null}
                      </div>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-0.5">
                    <button
                      type="button"
                      className="h-7 rounded-md px-2 text-[13px] font-medium text-text-2 hover:bg-paper-200 hover:text-text-1"
                      onClick={() => openEdit(c)}
                    >
                      {t.common.edit}
                    </button>
                    <button
                      type="button"
                      className="h-7 rounded-md px-2 text-[13px] font-medium text-text-3 hover:bg-paper-200 hover:text-danger"
                      onClick={() => setPendingDeleteContact(c)}
                    >
                      {t.common.delete}
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
          {contacts.length > PAGE_SIZE ? (
            <div className="flex items-center justify-between gap-3 border-t border-line bg-paper-100 px-3 py-2">
              <Button
                size="sm"
                variant="outline"
                disabled={pageIndex <= 0}
                onClick={() => setPage(pageIndex - 1)}
              >
                {t.contacts.prevPage}
              </Button>
              <span className="text-[13px] tabular-nums text-text-3">
                {fill(t.contacts.pageRange, {
                  from: pageIndex * PAGE_SIZE + 1,
                  to: Math.min((pageIndex + 1) * PAGE_SIZE, contacts.length),
                  total: contacts.length,
                })}
              </span>
              <Button
                size="sm"
                variant="outline"
                disabled={pageIndex >= pageCount - 1}
                onClick={() => setPage(pageIndex + 1)}
              >
                {t.contacts.nextPage}
              </Button>
            </div>
          ) : null}
        </div>
      )}

      {modal === 'contact' ? (
        <ModalShell
          title={editing ? t.contacts.editContact : t.contacts.addContactModal}
          desc={t.contacts.contactModalDesc}
          onClose={closeModal}
          wide
          footer={
            <div className="flex items-center justify-end gap-2.5">
              <Button variant="outline" onClick={closeModal} disabled={busy}>
                {t.common.cancel}
              </Button>
              <Button variant="ink" onClick={saveContact} disabled={busy}>
                {busy ? t.common.saving : t.common.save}
              </Button>
            </div>
          }
        >
          {error ? (
            <p className="mb-4 rounded-xl bg-danger-bg px-3.5 py-2.5 text-[13px] text-danger">
              {error}
            </p>
          ) : null}

          <div className="space-y-4">
            <Section title={t.contacts.nameLabel}>
              <Input
                className={cn(fieldInputClass, 'text-[16px] font-medium')}
                value={form.displayName}
                maxLength={128}
                placeholder={t.contacts.namePlaceholder}
                onChange={(e) => patchForm('displayName', e.target.value)}
              />
            </Section>

            <Section title={t.contacts.sectionEmails}>
              <div className="space-y-2.5">
                {form.emails.map((e, i) => (
                  <div
                    key={i}
                    className="flex items-center gap-2 rounded-xl border border-line bg-white p-1.5 pl-3"
                  >
                    <Input
                      className="h-9 flex-1 border-0 bg-transparent font-mono text-[14px] shadow-none focus-visible:ring-0"
                      value={e.value}
                      placeholder={t.contacts.emailPlaceholder}
                      onChange={(ev) => updateEmail(i, { value: ev.target.value })}
                    />
                    <button
                      type="button"
                      className={cn(
                        'shrink-0 rounded-lg px-2.5 py-1.5 text-[12px] font-medium transition-colors',
                        e.is_primary
                          ? 'bg-action text-action-fg'
                          : 'text-text-3 hover:bg-paper-100 hover:text-text-1',
                      )}
                      onClick={() => updateEmail(i, { is_primary: true })}
                    >
                      {t.contacts.primaryEmail}
                    </button>
                    {form.emails.length > 1 ? (
                      <button
                        type="button"
                        className="mr-1 shrink-0 rounded-lg p-1.5 text-text-4 hover:bg-danger-bg hover:text-danger"
                        onClick={() =>
                          setForm((prev) => {
                            const emails = prev.emails.filter((_, idx) => idx !== i)
                            if (!emails.some((x) => x.is_primary) && emails[0]) {
                              emails[0].is_primary = true
                            }
                            return { ...prev, emails }
                          })
                        }
                        aria-label={t.common.delete}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    ) : null}
                  </div>
                ))}
                {form.emails.length < 10 ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-[13px] font-medium text-text-3 transition-colors hover:bg-white hover:text-text-1"
                    onClick={() =>
                      setForm((prev) => ({
                        ...prev,
                        emails: [
                          ...prev.emails,
                          { value: '', label: 'work', is_primary: false },
                        ],
                      }))
                    }
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {t.contacts.addEmail}
                  </button>
                ) : null}
              </div>
            </Section>

            <Section title={t.contacts.sectionWork}>
              <div className="grid gap-3.5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <Field label={t.contacts.organizationLabel}>
                    <Input
                      className={fieldInputClass}
                      value={form.organization}
                      maxLength={128}
                      placeholder={t.contacts.organizationPlaceholder}
                      onChange={(e) => patchForm('organization', e.target.value)}
                    />
                  </Field>
                </div>
                <Field label={t.contacts.departmentLabel}>
                  <Input
                    className={fieldInputClass}
                    value={form.department}
                    maxLength={128}
                    placeholder={t.contacts.departmentPlaceholder}
                    onChange={(e) => patchForm('department', e.target.value)}
                  />
                </Field>
                <Field label={t.contacts.jobTitleLabel}>
                  <Input
                    className={fieldInputClass}
                    value={form.jobTitle}
                    maxLength={128}
                    placeholder={t.contacts.jobTitlePlaceholder}
                    onChange={(e) => patchForm('jobTitle', e.target.value)}
                  />
                </Field>
                <div className="sm:col-span-2">
                  <Field label={t.contacts.relationLabel}>
                    <Input
                      className={fieldInputClass}
                      value={form.relation}
                      maxLength={40}
                      placeholder={t.contacts.relationPlaceholder}
                      onChange={(e) => patchForm('relation', e.target.value)}
                    />
                  </Field>
                </div>
              </div>
            </Section>

            <Section title={t.contacts.groupsLabel}>
              <div className="relative" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  className={cn(
                    fieldInputClass,
                    'flex w-full items-center justify-between border border-line bg-white px-3.5 text-left text-[14px]',
                    groupPickerOpen && 'border-action',
                  )}
                  onClick={() => {
                    setGroupPickerOpen((o) => !o)
                    setGroupPickerQuery('')
                  }}
                >
                  <span
                    className={
                      form.selectedGroup ? 'text-text-1' : 'text-text-3'
                    }
                  >
                    {form.selectedGroup
                      ? groupNameById.get(form.selectedGroup) || form.selectedGroup
                      : t.contacts.noGroup}
                  </span>
                  <ChevronDown
                    className={cn(
                      'h-4 w-4 shrink-0 text-text-3 transition-transform',
                      groupPickerOpen && 'rotate-180',
                    )}
                  />
                </button>
                {groupPickerOpen ? (
                  <div className="absolute left-0 right-0 top-full z-30 mt-1.5 flex flex-col overflow-hidden rounded-xl border border-line bg-white shadow-lg">
                    {groups.length > 5 ? (
                      <div className="border-b border-line p-2">
                        <div className="relative">
                          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-3" />
                          <Input
                            autoFocus={!creatingGroupInline}
                            className="h-8 rounded-lg border-line pl-8 text-[13px] shadow-none"
                            placeholder={t.contacts.groupSearchPlaceholder}
                            value={groupPickerQuery}
                            onChange={(e) => setGroupPickerQuery(e.target.value)}
                          />
                        </div>
                      </div>
                    ) : null}
                    <div className="max-h-48 overflow-y-auto py-1">
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-[14px] hover:bg-paper-100"
                        onClick={() => {
                          patchForm('selectedGroup', '')
                          setGroupPickerOpen(false)
                          setGroupPickerQuery('')
                          setCreatingGroupInline(false)
                        }}
                      >
                        <span className="text-text-3">{t.contacts.noGroup}</span>
                        {!form.selectedGroup ? (
                          <Check className="h-4 w-4 text-text-1" />
                        ) : null}
                      </button>
                      {filteredPickerGroups.map((g) => {
                        const on = form.selectedGroup === g.group_id
                        return (
                          <button
                            key={g.group_id}
                            type="button"
                            className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-[14px] hover:bg-paper-100"
                            onClick={() => {
                              patchForm('selectedGroup', g.group_id)
                              setGroupPickerOpen(false)
                              setGroupPickerQuery('')
                              setCreatingGroupInline(false)
                            }}
                          >
                            <span className={on ? 'font-medium text-text-1' : 'text-text-1'}>
                              {g.name}
                            </span>
                            {on ? <Check className="h-4 w-4 text-text-1" /> : null}
                          </button>
                        )
                      })}
                      {groups.length === 0 ? (
                        <p className="px-3 py-2.5 text-[13px] text-text-3">
                          {t.contacts.noCustomGroups}
                        </p>
                      ) : filteredPickerGroups.length === 0 ? (
                        <p className="px-3 py-2.5 text-[13px] text-text-3">
                          {t.contacts.noMatchingGroups}
                        </p>
                      ) : null}
                    </div>
                    <div className="shrink-0 border-t border-line bg-paper-50 p-2">
                      {creatingGroupInline ? (
                        <div className="flex items-center gap-2">
                          <Input
                            autoFocus
                            className="h-8 flex-1 rounded-lg border-line text-[13px] shadow-none"
                            placeholder={t.contacts.groupNameLabel}
                            value={groupName}
                            maxLength={40}
                            onChange={(e) => setGroupName(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                e.preventDefault()
                                void createGroup({ assignToForm: true, keepContactModal: true })
                              }
                            }}
                          />
                          <Button
                            type="button"
                            variant="ink"
                            size="sm"
                            disabled={busy}
                            onClick={() =>
                              void createGroup({ assignToForm: true, keepContactModal: true })
                            }
                          >
                            {busy ? t.common.creating : t.common.create}
                          </Button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="flex w-full items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-[13px] text-text-3 hover:bg-paper-200"
                          onClick={() => {
                            setCreatingGroupInline(true)
                            setGroupName('')
                            setError(null)
                          }}
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {t.contacts.newGroup}
                        </button>
                      )}
                    </div>
                  </div>
                ) : null}
              </div>
            </Section>

            <Section title={t.contacts.noteLabel}>
              <textarea
                className="min-h-[88px] w-full resize-y rounded-xl border border-line bg-white px-3.5 py-3 text-[14px] leading-relaxed outline-none transition-colors focus:border-action"
                value={form.note}
                maxLength={200}
                placeholder={t.contacts.notePlaceholder}
                onChange={(e) => patchForm('note', e.target.value)}
              />
              <div className="mt-1 text-right text-[12px] tabular-nums text-text-4">
                {form.note.length}/200
              </div>
            </Section>

            {editing && (editing.message_count || editing.last_seen_at) ? (
              <p
                className="px-1 text-[12px] text-text-4"
                title={
                  editing.last_seen_at
                    ? formatZonedTitle(editing.last_seen_at, lang)
                    : undefined
                }
              >
                {t.contacts.activityLabel}
                {' · '}
                {editing.message_count
                  ? fill(t.contacts.messagesCount, { n: editing.message_count })
                  : null}
                {editing.last_seen_at
                  ? ` · ${fill(t.contacts.lastSeen, {
                      t: formatRelativeTime(editing.last_seen_at, lang),
                    })}`
                  : null}
              </p>
            ) : null}
          </div>
        </ModalShell>
      ) : null}

      {modal === 'group' ? (
        <ModalShell title={t.contacts.newGroupTitle} onClose={closeModal}>
          {error ? (
            <p className="mb-3 text-sm text-danger">{error}</p>
          ) : null}
          <Label htmlFor="g-name">{t.contacts.groupNameLabel}</Label>
          <Input
            id="g-name"
            className="mt-1.5"
            value={groupName}
            maxLength={40}
            onChange={(e) => setGroupName(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button variant="ink" onClick={() => void createGroup()} disabled={busy}>
              {busy ? t.common.creating : t.common.create}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'rename-group' && renameGroup ? (
        <ModalShell title={t.contacts.renameGroupTitle} onClose={closeModal}>
          {error ? (
            <p className="mb-3 text-sm text-danger">{error}</p>
          ) : null}
          <Label htmlFor="g-rename">{t.contacts.groupNameLabel}</Label>
          <Input
            id="g-rename"
            className="mt-1.5"
            value={groupName}
            maxLength={40}
            onChange={(e) => setGroupName(e.target.value)}
          />
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button variant="ink" onClick={saveRenameGroup} disabled={busy}>
              {busy ? t.common.saving : t.common.save}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      {modal === 'manage-groups' ? (
        <ModalShell
          title={t.contacts.manageGroupsTitle}
          desc={t.contacts.manageGroupsDesc}
          onClose={closeModal}
          wide
          footer={
            <div className="flex items-center justify-between gap-2">
              <Button
                variant="outline"
                onClick={() => {
                  setGroupName('')
                  setModal('group')
                }}
              >
                <Plus className="h-4 w-4" />
                {t.contacts.newGroup}
              </Button>
              <Button variant="ink" onClick={closeModal}>
                {t.common.done}
              </Button>
            </div>
          }
        >
          {groups.length === 0 ? (
            <p className="py-6 text-center text-sm text-text-3">{t.contacts.noCustomGroups}</p>
          ) : (
            <ul className="divide-y divide-line">
              {groups.map((g) => (
                <li key={g.group_id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-[16px] font-medium">{g.name}</div>
                    <div className="text-[14px] text-text-3">
                      {fill(t.contacts.memberCount, { n: g.member_count })}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3 text-sm">
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 text-accent"
                      onClick={() => {
                        setRenameGroup(g)
                        setGroupName(g.name)
                        setModal('rename-group')
                      }}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      {t.contacts.rename}
                    </button>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 text-text-3 hover:text-danger"
                      onClick={() => setPendingDeleteGroup(g)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      {t.common.delete}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </ModalShell>
      ) : null}

      {modal === 'merge' ? (
        <ModalShell
          title={t.contacts.mergeTitle}
          desc={t.contacts.mergeDesc}
          onClose={closeModal}
          wide
        >
          {error ? (
            <p className="mb-3 text-sm text-danger">{error}</p>
          ) : null}
          <div className="space-y-3">
            <div>
              <Label>{t.contacts.mergeKeep}</Label>
              <select
                className="mt-1.5 h-10 w-full rounded-lg border border-line bg-white px-2 text-sm"
                value={mergeKeepId}
                onChange={(e) => setMergeKeepId(e.target.value)}
              >
                {(data?.contacts || []).map((c) => (
                  <option key={c.contact_id} value={c.contact_id}>
                    {(c.display_name || c.email) + ` <${c.email}>`}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>{t.contacts.mergeInto}</Label>
              <select
                className="mt-1.5 h-10 w-full rounded-lg border border-line bg-white px-2 text-sm"
                value={mergeOtherId}
                onChange={(e) => setMergeOtherId(e.target.value)}
              >
                {(data?.contacts || [])
                  .filter((c) => c.contact_id !== mergeKeepId)
                  .map((c) => (
                    <option key={c.contact_id} value={c.contact_id}>
                      {(c.display_name || c.email) + ` <${c.email}>`}
                    </option>
                  ))}
              </select>
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={closeModal} disabled={busy}>
              {t.common.cancel}
            </Button>
            <Button variant="ink" onClick={runMerge} disabled={busy || !mergeOtherId}>
              {busy ? t.common.saving : t.contacts.mergeContact}
            </Button>
          </div>
        </ModalShell>
      ) : null}

      <ConfirmDialog
        open={Boolean(pendingDeleteContact)}
        destructive
        busy={deleting}
        error={dialogError}
        title={t.contacts.deleteContactTitle}
        description={fill(t.contacts.deleteContactDesc, {
          email: pendingDeleteContact?.email || '',
        })}
        confirmLabel={t.common.delete}
        onClose={() => {
          setDialogError(null)
          setPendingDeleteContact(null)
        }}
        onConfirm={() => void confirmDeleteContact()}
      />
      <ConfirmDialog
        open={Boolean(pendingDeleteGroup)}
        destructive
        busy={deleting}
        error={dialogError}
        title={t.contacts.deleteGroupTitle}
        description={fill(t.contacts.deleteGroupDesc, {
          name: pendingDeleteGroup?.name || '',
        })}
        confirmLabel={t.common.delete}
        onClose={() => {
          setDialogError(null)
          setPendingDeleteGroup(null)
        }}
        onConfirm={() => void confirmDeleteGroup()}
      />
    </div>
  )
}
