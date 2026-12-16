/** `daily_send_limit` / `storage_quota_bytes` <= 0 means unlimited. null/undefined does not. */
export function isUnlimited(v: number | null | undefined): boolean {
  return v != null && Number(v) <= 0
}

/** Keep a 0 allocation only when this mailbox and the account are already unlimited. */
export function canKeepZero(
  current: number | null | undefined,
  account: number | null | undefined,
): boolean {
  return isUnlimited(current) && isUnlimited(account)
}

const DEFAULT_INBOX_DAILY_SEND = 50
const DEFAULT_INBOX_STORAGE_BYTES = 1 * 1024 * 1024 * 1024

function consume(v: number | null | undefined): number {
  if (v == null || isUnlimited(v)) return 0
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

export function accountQuota(input: {
  accountSend: number | null | undefined
  accountStorage: number | null | undefined
  inboxes: Array<{
    daily_send_limit?: number | null
    storage_quota_bytes?: number | null
  }>
  maxInboxes: number | null | undefined
  inboxCount: number | null | undefined
}) {
  const sendUnlimited = isUnlimited(input.accountSend)
  const storageUnlimited = isUnlimited(input.accountStorage)
  const accountTotalSend = Number(input.accountSend ?? 0)
  const accountTotalStorage = Number(input.accountStorage ?? 0)
  const allocatedSend = input.inboxes.reduce((n, b) => n + consume(b.daily_send_limit), 0)
  const allocatedStorage = input.inboxes.reduce(
    (n, b) => n + consume(b.storage_quota_bytes),
    0,
  )
  const availableSend = sendUnlimited
    ? Number.POSITIVE_INFINITY
    : Math.max(0, accountTotalSend - allocatedSend)
  const availableStorage = storageUnlimited
    ? Number.POSITIVE_INFINITY
    : Math.max(0, accountTotalStorage - allocatedStorage)
  const maxInboxes = input.maxInboxes
  const inboxCount = input.inboxCount ?? 0
  const atCap = maxInboxes != null && maxInboxes >= 0 && inboxCount >= maxInboxes
  const slotsLeft =
    maxInboxes != null && maxInboxes >= 0 ? Math.max(1, maxInboxes - inboxCount) : 1
  const split = (remaining: number, cap: number) => {
    if (!Number.isFinite(remaining)) return 0
    let n = Math.min(cap, Math.floor(remaining / slotsLeft))
    if (n <= 0 && remaining > 0) n = remaining
    return Math.max(0, n)
  }
  return {
    sendUnlimited,
    storageUnlimited,
    accountTotalSend,
    accountTotalStorage,
    allocatedSend,
    allocatedStorage,
    availableSend,
    availableStorage,
    atCap,
    sendShort: !sendUnlimited && availableSend <= 0,
    storageShort: !storageUnlimited && availableStorage <= 0,
    // Unlimited pools allocate 0/0, matching backend default_allocation.
    createAllocSend: sendUnlimited ? 0 : split(availableSend, DEFAULT_INBOX_DAILY_SEND),
    createAllocStorage: storageUnlimited
      ? 0
      : split(availableStorage, DEFAULT_INBOX_STORAGE_BYTES),
  }
}

export type QuotaEditIssue =
  | 'send-invalid'
  | 'send-zero'
  | 'send-cap'
  | 'storage-invalid'
  | 'storage-zero'

export function quotaEditIssue(input: {
  send: number
  gib: number
  currentSend: number | null | undefined
  currentStorage: number | null | undefined
  accountSend: number | null | undefined
  accountStorage: number | null | undefined
  mailboxSendCap: number
}): QuotaEditIssue | null {
  const { send, gib } = input
  if (!Number.isFinite(send) || send < 0 || !Number.isInteger(send)) return 'send-invalid'
  if (send === 0 && !canKeepZero(input.currentSend, input.accountSend)) return 'send-zero'
  if (send > input.mailboxSendCap) return 'send-cap'
  if (!Number.isFinite(gib) || gib < 0) return 'storage-invalid'
  const bytes = Math.round(gib * 1024 * 1024 * 1024)
  if (bytes <= 0 && !canKeepZero(input.currentStorage, input.accountStorage)) {
    return 'storage-zero'
  }
  return null
}
