/** Mask an API key for UI: `sk-xxxx****yyyy` (first 4 + last 4 of the secret body). */
export function maskApiKey(raw: string | null | undefined): string {
  const key = (raw || '').trim()
  if (!key) return 'sk-****'

  let body = key
  if (body.startsWith('sk-') || body.startsWith('am_') || body.startsWith('ak_')) {
    body = body.slice(3)
  } else if (body.startsWith('llm_')) {
    body = body.slice(4)
  }

  if (body.length <= 8) {
    if (body.length <= 2) return 'sk-****'
    const half = Math.max(1, Math.floor(body.length / 2))
    return `sk-${body.slice(0, half)}****${body.slice(-half)}`
  }
  return `sk-${body.slice(0, 4)}****${body.slice(-4)}`
}
