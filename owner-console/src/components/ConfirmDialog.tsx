import { Button } from '@/components/ui/button'
import { ModalShell } from '@/components/AgentConnectModal'

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = '确认',
  cancelLabel = '取消',
  destructive,
  busy,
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
  onConfirm: () => void
  onClose: () => void
}) {
  if (!open) return null
  return (
    <ModalShell
      title={title}
      desc={<span className="whitespace-pre-line">{description}</span>}
      onClose={busy ? () => {} : onClose}
    >
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose} disabled={busy}>
          {cancelLabel}
        </Button>
        <Button
          variant={destructive ? 'destructive' : 'ink'}
          onClick={onConfirm}
          disabled={busy}
        >
          {busy ? '处理中…' : confirmLabel}
        </Button>
      </div>
    </ModalShell>
  )
}
