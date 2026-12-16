import { useCallback, useEffect, useState } from 'react'
import { Copy, Radio, Trash2 } from 'lucide-react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { EmptyState, InlineError, PageSkeleton } from '@/components/EmptyState'
import { PageHeader } from '@/components/PageHeader'
import { toast } from '@/components/Toast'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { fill, useConsoleCopy } from '@/i18n/console'
import { useLang } from '@/i18n/lang'
import { apiFetch } from '@/lib/api'
import { humanizeError } from '@/lib/errors'
import { formatDateTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

const COMMON_EVENTS = [
  'message.received',
  'message.sent',
  'message.delivered',
  'message.bounced',
  'message.rejected',
  'message.complained',
] as const

type Webhook = {
  webhook_id: string
  url: string
  event_types?: string[] | null
  enabled: boolean
  created_at: string
}

type WebhookList = {
  webhooks: Webhook[]
}

type CreatedWebhook = Webhook & {
  secret?: string
}

function parseExtraEvents(raw: string) {
  return raw
    .split(/[,，\s]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

export function WebhooksPage() {
  const token = useAuthStore((s) => s.token)
  const t = useConsoleCopy()
  const { lang } = useLang()
  const [items, setItems] = useState<Webhook[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [url, setUrl] = useState('')
  const [checked, setChecked] = useState<string[]>([])
  const [extraEvents, setExtraEvents] = useState('')
  const [enabled, setEnabled] = useState(true)
  const [busy, setBusy] = useState(false)
  const [secret, setSecret] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Webhook | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [dialogError, setDialogError] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!token) return
    const res = await apiFetch<WebhookList>(
      '/v0/extensions/llmworld/owner/webhooks',
      token,
    )
    setItems(res.webhooks || [])
  }, [token])

  useEffect(() => {
    if (!token) return
    let cancelled = false
    setError(null)
    load().catch((err) => {
      if (!cancelled) setError(humanizeError(err, t.common.loadFailed))
    })
    return () => {
      cancelled = true
    }
  }, [token, load, t.common.loadFailed])

  function toggleEvent(name: string) {
    setChecked((prev) =>
      prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name],
    )
    if (formError) setFormError(null)
  }

  async function createWebhook() {
    if (!token) return
    const endpoint = url.trim()
    if (!endpoint) {
      setFormError(t.webhooks.urlRequired)
      return
    }
    if (!endpoint.toLowerCase().startsWith('https://')) {
      setFormError(t.webhooks.urlHttps)
      return
    }
    const eventTypes = [...new Set([...checked, ...parseExtraEvents(extraEvents)])]
    setBusy(true)
    setFormError(null)
    const body: {
      url: string
      enabled: boolean
      event_types?: string[]
    } = { url: endpoint, enabled }
    if (eventTypes.length > 0) body.event_types = eventTypes
    try {
      const created = await apiFetch<CreatedWebhook>(
        '/v0/extensions/llmworld/owner/webhooks',
        token,
        { method: 'POST', body: JSON.stringify(body) },
      )
      setSecret(created.secret || null)
      setUrl('')
      setChecked([])
      setExtraEvents('')
      setEnabled(true)
      toast(t.webhooks.created)
      await load()
    } catch (err) {
      const code = (err as { payload?: { code?: string } }).payload?.code
      if (code === 'insecure_webhook_url') setFormError(t.webhooks.insecureUrl)
      else if (code === 'empty_event_types') setFormError(t.webhooks.emptyEvents)
      else setFormError(humanizeError(err, t.common.createFailed))
    } finally {
      setBusy(false)
    }
  }

  async function copySecret() {
    if (!secret) return
    try {
      await navigator.clipboard.writeText(secret)
      toast(t.common.copied)
    } catch {
      toast(t.webhooks.copyFailed, 'error')
    }
  }

  async function confirmDelete() {
    if (!token || !pendingDelete) return
    setDeleting(true)
    setDialogError(null)
    try {
      await apiFetch(
        `/v0/extensions/llmworld/owner/webhooks/${encodeURIComponent(pendingDelete.webhook_id)}`,
        token,
        { method: 'DELETE' },
      )
      toast(t.webhooks.deleted)
      setPendingDelete(null)
      await load()
    } catch (err) {
      setDialogError(humanizeError(err, t.common.deleteFailed))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="w-full space-y-5">
      <PageHeader title={t.webhooks.title} description={t.webhooks.subtitle} />

      {secret ? (
        <Card className="border-warning bg-warning-bg shadow-none">
          <CardContent className="space-y-3 p-5">
            <div>
              <p className="text-[15px] font-semibold text-text-1">{t.webhooks.secretTitle}</p>
              <p className="mt-1 text-[13px] leading-snug text-warning">{t.webhooks.secretWarning}</p>
            </div>
            <div className="flex flex-wrap items-start gap-2">
              <code className="min-w-0 flex-1 break-all rounded-lg border border-line bg-white px-3 py-2 font-mono text-[13px] text-text-1">
                {secret}
              </code>
              <Button type="button" variant="outline" onClick={() => void copySecret()}>
                <Copy className="h-3.5 w-3.5" />
                {t.common.copy}
              </Button>
            </div>
            <div className="flex justify-end">
              <Button type="button" variant="ink" onClick={() => setSecret(null)}>
                {t.webhooks.dismissSecret}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card className="border-line shadow-none">
        <CardContent className="space-y-4 p-5">
          {formError ? (
            <p
              role="alert"
              className="rounded-md bg-danger-bg px-3 py-2 text-[13px] leading-[18px] text-danger"
            >
              {formError}
            </p>
          ) : null}
          <div className="space-y-1.5">
            <Label htmlFor="webhook-url">{t.webhooks.urlLabel}</Label>
            <Input
              id="webhook-url"
              name="url"
              type="url"
              inputMode="url"
              autoComplete="off"
              placeholder={t.webhooks.urlPlaceholder}
              value={url}
              onChange={(e) => {
                setUrl(e.target.value)
                if (formError) setFormError(null)
              }}
            />
          </div>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium text-text-1">{t.webhooks.eventsLabel}</legend>
            <p className="text-[12px] leading-snug text-text-4">{t.webhooks.eventsHint}</p>
            <div className="flex flex-wrap gap-2">
              {COMMON_EVENTS.map((name) => {
                const on = checked.includes(name)
                return (
                  <label
                    key={name}
                    className={cn(
                      'inline-flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[13px]',
                      on
                        ? 'border-action bg-paper-100 text-text-1'
                        : 'border-line bg-white text-text-2',
                    )}
                  >
                    <input
                      type="checkbox"
                      className="h-3.5 w-3.5 accent-[var(--color-action)]"
                      checked={on}
                      onChange={() => toggleEvent(name)}
                    />
                    <span className="font-mono">{name}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>
          <div className="space-y-1.5">
            <Label htmlFor="webhook-extra">{t.webhooks.extraEventsLabel}</Label>
            <Input
              id="webhook-extra"
              name="event_types"
              placeholder={t.webhooks.extraEventsPlaceholder}
              value={extraEvents}
              onChange={(e) => setExtraEvents(e.target.value)}
            />
          </div>
          <label className="flex items-center gap-2 text-[13px] text-text-2">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[var(--color-action)]"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            {t.webhooks.enabledLabel}
          </label>
          <div className="flex justify-end">
            <Button type="button" variant="ink" disabled={busy} onClick={() => void createWebhook()}>
              {busy ? t.common.creating : t.webhooks.create}
            </Button>
          </div>
        </CardContent>
      </Card>

      {error ? (
        <InlineError
          message={error}
          onRetry={() => {
            setError(null)
            load().catch((err) => setError(humanizeError(err, t.common.loadFailed)))
          }}
        />
      ) : null}

      {!items ? (
        <PageSkeleton rows={2} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Radio className="h-6 w-6" />}
          title={t.webhooks.emptyTitle}
          description={t.webhooks.emptyDesc}
        />
      ) : (
        <div className="space-y-2">
          {items.map((wh) => {
            const events = (wh.event_types || []).filter(Boolean)
            return (
              <Card key={wh.webhook_id} className="border-line shadow-none">
                <CardContent className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="break-all font-mono text-[14px] text-text-1">{wh.url}</span>
                      <Badge variant={wh.enabled ? 'success' : 'secondary'}>
                        {wh.enabled ? t.webhooks.enabled : t.webhooks.disabled}
                      </Badge>
                    </div>
                    <p className="text-[13px] text-text-3">
                      {events.length ? events.join(', ') : t.webhooks.allEvents}
                    </p>
                    <p className="text-[12px] text-text-4">
                      {fill(t.webhooks.createdAt, {
                        time: formatDateTime(wh.created_at, lang),
                      })}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="text-text-3 hover:text-danger"
                    onClick={() => {
                      setDialogError(null)
                      setPendingDelete(wh)
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    {t.common.delete}
                  </Button>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        destructive
        busy={deleting}
        error={dialogError}
        title={t.webhooks.deleteTitle}
        description={fill(t.webhooks.deleteDesc, { url: pendingDelete?.url || '' })}
        confirmLabel={t.common.delete}
        onClose={() => {
          setDialogError(null)
          setPendingDelete(null)
        }}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  )
}
