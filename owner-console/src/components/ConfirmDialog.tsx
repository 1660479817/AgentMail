import { Button } from '@/components/ui/button'
import { ModalShell } from '@/components/AgentConnectModal'
import { useConsoleCopy } from '@/i18n/console'

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel,
  destructive,
  busy,
  error,
  onConfirm,
  onClose,
}: {
  open: boolean
  title: string
  description: string
  confirmLabel?: string
  cancelLabel?: string
  destructive?: boolean
  busy?: boolean
  error?: string | null
  onConfirm: () => void
  onClose: () => void
}) {
  const t = useConsoleCopy()
  if (!open) return null
  return (
    <ModalShell
      title={title}
      desc={<span className="whitespace-pre-line">{description}</span>}
      onClose={busy ? () => {} : onClose}
    >
      {error ? (
        <p
          role="alert"
          className="mb-3 rounded-md bg-danger-bg px-3 py-2 text-[13px] leading-[18px] text-danger"
        >
          {error}
        </p>
      ) : null}
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" type="button" onClick={onClose} disabled={busy}>
          {cancelLabel ?? t.common.cancel}
        </Button>
        <Button
          type="button"
          variant={destructive ? 'danger' : 'primary'}
          onClick={onConfirm}
          disabled={busy}
        >
          {busy ? t.common.processing : confirmLabel ?? t.common.confirm}
        </Button>
      </div>
    </ModalShell>
  )
}
