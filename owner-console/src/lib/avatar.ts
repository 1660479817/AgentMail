/** Client-side avatar prep — align with common product limits (GitHub/Slack-ish). */

export const AVATAR_MAX_BYTES = 1 * 1024 * 1024 // 1 MiB
export const AVATAR_MAX_EDGE = 1024 // Slack upper / GitHub-friendly
export const AVATAR_ACCEPT =
  'image/jpeg,image/png,image/webp,image/gif,image/svg+xml,.jpg,.jpeg,.png,.webp,.gif,.svg'

export const OWNER_PROFILE_CHANGED = 'owner-profile-changed'

export function notifyOwnerProfileChanged() {
  window.dispatchEvent(new Event(OWNER_PROFILE_CHANGED))
}

function extOf(name: string) {
  const i = name.lastIndexOf('.')
  return i >= 0 ? name.slice(i + 1).toLowerCase() : ''
}

/** Some OS file pickers leave File.type empty — infer from name / sniff. */
function detectKind(file: File): 'jpeg' | 'png' | 'webp' | 'gif' | 'svg' | null {
  const t = (file.type || '').toLowerCase()
  if (t === 'image/jpeg' || t === 'image/jpg') return 'jpeg'
  if (t === 'image/png') return 'png'
  if (t === 'image/webp') return 'webp'
  if (t === 'image/gif') return 'gif'
  if (t === 'image/svg+xml') return 'svg'
  const e = extOf(file.name)
  if (e === 'jpg' || e === 'jpeg') return 'jpeg'
  if (e === 'png') return 'png'
  if (e === 'webp') return 'webp'
  if (e === 'gif') return 'gif'
  if (e === 'svg') return 'svg'
  return null
}

function loadImageFromBlob(blob: Blob): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      resolve(img)
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('无法读取图片（若是 SVG，请确认文件有效）'))
    }
    img.src = url
  })
}

function canvasToBlob(
  canvas: HTMLCanvasElement,
  type: string,
  quality?: number,
): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error('导出头像失败'))),
      type,
      quality,
    )
  })
}

export type CropArea = { x: number; y: number; width: number; height: number }

async function encodeAvatarCanvas(
  canvas: HTMLCanvasElement,
  preferPng: boolean,
): Promise<File> {
  if (preferPng) {
    const png = await canvasToBlob(canvas, 'image/png')
    if (png.size <= AVATAR_MAX_BYTES) {
      return new File([png], 'avatar.png', { type: 'image/png' })
    }
  }
  let quality = 0.92
  let blob = await canvasToBlob(canvas, 'image/jpeg', quality)
  while (blob.size > AVATAR_MAX_BYTES && quality > 0.45) {
    quality -= 0.1
    blob = await canvasToBlob(canvas, 'image/jpeg', quality)
  }
  if (blob.size > AVATAR_MAX_BYTES) {
    throw new Error('压缩后仍超过 1MB，请换一张更小的图')
  }
  return new File([blob], 'avatar.jpg', { type: 'image/jpeg' })
}

/** Basic type/size gate before opening the crop dialog. */
export function assertAvatarSourceFile(file: File): void {
  const kind = detectKind(file)
  if (!kind) {
    throw new Error('请选择 jpeg / png / webp / gif / svg 图片')
  }
}

/**
 * Export the user-selected crop region (from react-easy-crop) as ≤1024 square File.
 * Round mask is UI-only; pixels remain square (GitLab / Cal.com / Nextcloud pattern).
 */
async function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const el = new Image()
    el.onload = () => resolve(el)
    el.onerror = () => reject(new Error('无法读取图片'))
    el.src = src
  })
}

/** Draw react-easy-crop region onto a square canvas (shared by export + live preview). */
export async function drawAvatarCrop(
  imageSrc: string,
  area: CropArea,
  rotation = 0,
  outputEdge = AVATAR_MAX_EDGE,
): Promise<HTMLCanvasElement> {
  const img = await loadImage(imageSrc)
  const out = Math.min(
    outputEdge,
    Math.max(64, Math.round(Math.min(area.width, area.height))),
  )
  const canvas = document.createElement('canvas')
  canvas.width = out
  canvas.height = out
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('浏览器不支持图片处理')

  const maxSize = Math.max(img.naturalWidth, img.naturalHeight)
  const safeArea = 2 * ((maxSize / 2) * Math.sqrt(2))
  const rotCanvas = document.createElement('canvas')
  rotCanvas.width = safeArea
  rotCanvas.height = safeArea
  const rotCtx = rotCanvas.getContext('2d')
  if (!rotCtx) throw new Error('浏览器不支持图片处理')

  rotCtx.fillStyle = '#111827'
  rotCtx.fillRect(0, 0, safeArea, safeArea)
  rotCtx.translate(safeArea / 2, safeArea / 2)
  rotCtx.rotate((rotation * Math.PI) / 180)
  rotCtx.translate(-img.naturalWidth / 2, -img.naturalHeight / 2)
  rotCtx.drawImage(img, 0, 0)

  const cropX = Math.round(safeArea / 2 - img.naturalWidth / 2 + area.x)
  const cropY = Math.round(safeArea / 2 - img.naturalHeight / 2 + area.y)
  ctx.drawImage(
    rotCanvas,
    cropX,
    cropY,
    area.width,
    area.height,
    0,
    0,
    out,
    out,
  )
  return canvas
}

/** Lightweight live preview (JPEG data URL) for crop dialog size rail. */
export async function previewAvatarCrop(
  imageSrc: string,
  area: CropArea,
  rotation = 0,
): Promise<string> {
  const canvas = await drawAvatarCrop(imageSrc, area, rotation, 128)
  return canvas.toDataURL('image/jpeg', 0.82)
}

export async function cropAvatarFile(
  imageSrc: string,
  area: CropArea,
  rotation = 0,
  sourceMime?: string,
): Promise<File> {
  const canvas = await drawAvatarCrop(imageSrc, area, rotation, AVATAR_MAX_EDGE)
  const mime = (sourceMime || '').toLowerCase()
  const preferPng =
    mime.includes('png') || mime.includes('svg') || mime.includes('webp')
  return encodeAvatarCanvas(canvas, preferPng)
}

/**
 * Fallback center-crop (no dialog). Prefer {@link cropAvatarFile} after interactive crop.
 */
export async function prepareAvatarFile(file: File): Promise<File> {
  const kind = detectKind(file)
  if (!kind) {
    throw new Error('请选择 jpeg / png / webp / gif / svg 图片')
  }

  const img = await loadImageFromBlob(file)
  const w = img.naturalWidth || img.width
  const h = img.naturalHeight || img.height
  if (!w || !h) {
    throw new Error('无法获取图片尺寸')
  }
  if (w < 64 || h < 64) {
    throw new Error('头像边长至少 64 像素')
  }

  const side = Math.min(w, h)
  const sx = Math.floor((w - side) / 2)
  const sy = Math.floor((h - side) / 2)
  const out = Math.min(AVATAR_MAX_EDGE, side)
  const canvas = document.createElement('canvas')
  canvas.width = out
  canvas.height = out
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('浏览器不支持图片处理')
  ctx.fillStyle = '#111827'
  ctx.fillRect(0, 0, out, out)
  ctx.drawImage(img, sx, sy, side, side, 0, 0, out, out)

  const preferPng = kind === 'png' || kind === 'svg' || kind === 'webp'
  return encodeAvatarCanvas(canvas, preferPng)
}
