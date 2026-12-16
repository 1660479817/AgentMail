import { useCallback, useEffect, useState } from 'react'
import Cropper, { type Area } from 'react-easy-crop'
import { Minus, Plus, RotateCw, Undo2, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useConsoleCopy } from '@/i18n/console'
import { cropAvatarFile } from '@/lib/avatar'

const MIN_ZOOM = 1
const MAX_ZOOM = 3
const ZOOM_STEP = 0.05

type Props = {
  file: File | null
  open: boolean
  busy?: boolean
  onClose: () => void
  onConfirm: (file: File) => void | Promise<void>
}

/**
 * Layout closer to Slack / LinkedIn croppers:
 * edge-to-edge stage + toolbar, not a floating inset box.
 */
export function AvatarCropDialog({
  file,
  open,
  busy = false,
  onClose,
  onConfirm,
}: Props) {
  const [imageUrl, setImageUrl] = useState<string | null>(null)
  const [crop, setCrop] = useState({ x: 0, y: 0 })
  const [zoom, setZoom] = useState(MIN_ZOOM)
  const [rotation, setRotation] = useState(0)
  const [areaPixels, setAreaPixels] = useState<Area | null>(null)
  const [localBusy, setLocalBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const t = useConsoleCopy()

  useEffect(() => {
    if (!file || !open) {
      setImageUrl(null)
      return
    }
    const url = URL.createObjectURL(file)
    setImageUrl(url)
    setCrop({ x: 0, y: 0 })
    setZoom(MIN_ZOOM)
    setRotation(0)
    setAreaPixels(null)
    setError(null)
    return () => URL.revokeObjectURL(url)
  }, [file, open])

  const onCropComplete = useCallback((_: Area, pixels: Area) => {
    setAreaPixels(pixels)
  }, [])

  function resetView() {
    setCrop({ x: 0, y: 0 })
    setZoom(MIN_ZOOM)
    setRotation(0)
  }

  if (!open || !file) return null

  const locked = busy || localBusy
  const disabled = locked || !imageUrl || !areaPixels

  async function handleSave() {
    if (!imageUrl || !areaPixels || !file) return
    setLocalBusy(true)
    setError(null)
    try {
      const out = await cropAvatarFile(
        imageUrl,
        areaPixels,
        rotation,
        file.type,
      )
      await onConfirm(out)
    } catch (err) {
      setError(err instanceof Error ? err.message : t.crop.cropFailed)
    } finally {
      setLocalBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0b0f17]/55 p-4 backdrop-blur-[2px]">
      <div
        role="dialog"
        aria-modal
        aria-labelledby="avatar-crop-title"
        className="relative flex w-full max-w-[520px] flex-col overflow-hidden rounded-2xl bg-white shadow-[0_28px_80px_-28px_rgba(15,23,42,0.55)]"
      >
        <header className="flex items-start justify-between gap-3 border-b border-[#eef0f3] px-5 py-4">
          <div className="min-w-0">
            <h2
              id="avatar-crop-title"
              className="text-[16px] font-semibold tracking-tight text-[#111827]"
            >
              {t.crop.title}
            </h2>
            <p className="mt-0.5 text-[14px] text-text-3">
              {t.crop.hint}
            </p>
          </div>
          <button
            type="button"
            disabled={locked}
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#9ca3af] transition-colors hover:bg-[#f3f4f6] hover:text-[#374151] disabled:opacity-40"
            aria-label={t.crop.close}
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        {/* Edge-to-edge stage — Slack / LinkedIn style */}
        <div className="relative h-[320px] bg-[#0b0f17]">
          {imageUrl ? (
            <Cropper
              image={imageUrl}
              crop={crop}
              zoom={zoom}
              rotation={rotation}
              aspect={1}
              cropShape="round"
              showGrid={false}
              objectFit="horizontal-cover"
              onCropChange={setCrop}
              onZoomChange={setZoom}
              onCropComplete={onCropComplete}
              minZoom={MIN_ZOOM}
              maxZoom={MAX_ZOOM}
              style={{
                containerStyle: { backgroundColor: '#0b0f17' },
                cropAreaStyle: {
                  border: '2px solid rgba(255,255,255,0.92)',
                  boxShadow:
                    '0 0 0 1px rgba(255,255,255,0.2), 0 0 0 9999px rgba(11,15,23,0.62)',
                  color: 'transparent',
                },
              }}
            />
          ) : null}
        </div>

        <div className="space-y-4 px-5 py-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex min-w-[200px] flex-1 items-center gap-2">
              <button
                type="button"
                disabled={locked || zoom <= MIN_ZOOM}
                aria-label={t.crop.zoomOut}
                onClick={() =>
                  setZoom((z) =>
                    Math.max(MIN_ZOOM, +(z - ZOOM_STEP).toFixed(2)),
                  )
                }
                className="rounded-md p-1 text-[#9ca3af] hover:bg-[#f3f4f6] hover:text-[#111827] disabled:opacity-35"
              >
                <Minus className="h-3.5 w-3.5" strokeWidth={2.25} />
              </button>
              <input
                type="range"
                min={MIN_ZOOM}
                max={MAX_ZOOM}
                step={ZOOM_STEP}
                value={zoom}
                disabled={locked}
                onChange={(e) => setZoom(Number(e.target.value))}
                className="h-1.5 flex-1 cursor-pointer appearance-none rounded-full bg-[#e5e7eb] disabled:opacity-40 [&::-webkit-slider-thumb]:h-3.5 [&::-webkit-slider-thumb]:w-3.5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-[#1A73E8] [&::-moz-range-thumb]:h-3.5 [&::-moz-range-thumb]:w-3.5 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-[#1A73E8]"
                aria-label={t.crop.zoom}
              />
              <button
                type="button"
                disabled={locked || zoom >= MAX_ZOOM}
                aria-label={t.crop.zoomIn}
                onClick={() =>
                  setZoom((z) =>
                    Math.min(MAX_ZOOM, +(z + ZOOM_STEP).toFixed(2)),
                  )
                }
                className="rounded-md p-1 text-[#9ca3af] hover:bg-[#f3f4f6] hover:text-[#111827] disabled:opacity-35"
              >
                <Plus className="h-3.5 w-3.5" strokeWidth={2.25} />
              </button>
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                disabled={locked}
                onClick={() => setRotation((r) => (r + 90) % 360)}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[14px] font-medium text-[#4b5563] transition-colors hover:bg-[#f3f4f6] hover:text-[#111827] disabled:opacity-40"
              >
                <RotateCw className="h-3.5 w-3.5" />
                {t.crop.rotate}
              </button>
              <button
                type="button"
                disabled={locked}
                onClick={resetView}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[14px] font-medium text-[#4b5563] transition-colors hover:bg-[#f3f4f6] hover:text-[#111827] disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" />
                {t.crop.reset}
              </button>
            </div>
          </div>

          {error ? (
            <p className="text-sm text-[var(--color-destructive)]">{error}</p>
          ) : null}
        </div>

        <footer className="flex items-center justify-end gap-2 border-t border-[#eef0f3] bg-[#fafbfc] px-5 py-3.5">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={locked}
            onClick={onClose}
            className="text-[#4b5563]"
          >
            {t.common.cancel}
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={disabled}
            onClick={() => void handleSave()}
          >
            {locked ? t.common.saving : t.crop.saveAvatar}
          </Button>
        </footer>
      </div>
    </div>
  )
}
