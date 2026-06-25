import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react'

const PDF_W = 595
const PDF_H = 842

export function severityBorderClass(severity: string, classification?: string): string {
  if (classification === 'needs_review') return 'border-l-sky-500 bg-sky-50/40'
  if (classification === 'missing_required') return 'border-l-red-600 bg-red-50/50'
  if (classification === 'pattern_mismatch') return 'border-l-orange-500 bg-orange-50/50'
  switch (severity) {
    case 'critical':
      return 'border-l-red-500 bg-red-50/40'
    case 'warning':
      return 'border-l-amber-500 bg-amber-50/40'
    case 'ignored':
      return 'border-l-neutral-400 bg-neutral-50/50'
    case 'info':
      return 'border-l-sky-400 bg-sky-50/30'
    default:
      return 'border-l-brand/40 bg-brand-light/20'
  }
}

export function severityRingClass(severity: string, classification?: string): string {
  if (classification === 'needs_review') return 'ring-2 ring-sky-400 ring-offset-2'
  if (classification === 'missing_required') return 'ring-2 ring-red-600 ring-offset-2'
  if (classification === 'pattern_mismatch') return 'ring-2 ring-orange-400 ring-offset-2'
  switch (severity) {
    case 'critical':
      return 'ring-2 ring-red-500 ring-offset-2'
    case 'warning':
      return 'ring-2 ring-amber-400 ring-offset-2'
    default:
      return 'ring-2 ring-brand/50 ring-offset-2'
  }
}

type Props = {
  title: string
  getImageUrl: (page: number, renderZoom: number) => string
  page: number
  pageCount: number
  onPageChange: (page: number) => void
  highlightBbox?: number[] | null
  active?: boolean
  pdfWidth?: number
  pdfHeight?: number
  maxHeight?: string
  fillHeight?: boolean
}

export function PdfPreviewPanel({
  title,
  getImageUrl,
  page,
  pageCount,
  onPageChange,
  highlightBbox,
  active = false,
  pdfWidth = PDF_W,
  pdfHeight = PDF_H,
  maxHeight = 'min(75vh, 900px)',
  fillHeight = false,
}: Props) {
  const [zoom, setZoom] = useState(1)
  const containerRef = useRef<HTMLDivElement>(null)

  const clampZoom = (z: number) => Math.min(2.5, Math.max(0.75, z))
  const renderZoom = zoom

  useEffect(() => {
    setZoom(1)
  }, [page])

  const imageUrl = useMemo(() => getImageUrl(page, renderZoom), [getImageUrl, page, renderZoom])

  const bboxStyle =
    highlightBbox && highlightBbox.length >= 4
      ? {
          left: `${(highlightBbox[0] / pdfWidth) * 100}%`,
          top: `${(highlightBbox[1] / pdfHeight) * 100}%`,
          width: `${((highlightBbox[2] - highlightBbox[0]) / pdfWidth) * 100}%`,
          height: `${((highlightBbox[3] - highlightBbox[1]) / pdfHeight) * 100}%`,
        }
      : null

  return (
    <div className={`flex flex-col rounded-xl border border-surface-border bg-canvas-dark/30 ${fillHeight ? 'min-h-0 flex-1' : ''} ${active ? 'ring-2 ring-brand/30' : ''}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-surface-border px-3 py-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">{title}</span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="btn-ghost p-1.5"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="min-w-[4rem] text-center text-xs font-medium text-ink">
            {page} / {pageCount}
          </span>
          <button
            type="button"
            className="btn-ghost p-1.5"
            disabled={page >= pageCount}
            onClick={() => onPageChange(page + 1)}
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <span className="mx-1 h-4 w-px bg-surface-border" />
          <button type="button" className="btn-ghost p-1.5" onClick={() => setZoom((z) => clampZoom(z - 0.25))} aria-label="Zoom out">
            <ZoomOut className="h-4 w-4" />
          </button>
          <span className="w-10 text-center text-xs text-ink-muted">{Math.round(zoom * 100)}%</span>
          <button type="button" className="btn-ghost p-1.5" onClick={() => setZoom((z) => clampZoom(z + 0.25))} aria-label="Zoom in">
            <ZoomIn className="h-4 w-4" />
          </button>
          <button type="button" className="btn-ghost p-1.5" onClick={() => setZoom(1)} aria-label="Reset zoom">
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
      <div
        ref={containerRef}
        className={`overflow-auto p-3 ${fillHeight ? 'min-h-0 flex-1' : ''}`}
        style={fillHeight ? undefined : { maxHeight }}
      >
        <div className="relative mx-auto w-fit">
          <img
            key={imageUrl}
            src={imageUrl}
            alt={`${title} page ${page}`}
            className="block rounded-lg border border-surface-border bg-white shadow-soft"
            style={{ width: `${pdfWidth * renderZoom}px`, height: 'auto' }}
          />
          {bboxStyle && (
            <div
              className="pointer-events-none absolute rounded border-2 border-red-500 bg-red-500/10"
              style={bboxStyle}
            />
          )}
        </div>
      </div>
    </div>
  )
}

type ThumbnailStripProps = {
  pageCount: number
  currentPage: number
  onSelect: (page: number) => void
  thumbnailUrl: (page: number) => string
}

export function PageThumbnailStrip({ pageCount, currentPage, onSelect, thumbnailUrl }: ThumbnailStripProps) {
  if (pageCount <= 1) return null
  return (
    <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
      {Array.from({ length: pageCount }, (_, i) => i + 1).map((p) => (
        <button
          key={p}
          type="button"
          onClick={() => onSelect(p)}
          className={`shrink-0 overflow-hidden rounded-lg border-2 transition ${
            p === currentPage ? 'border-brand shadow-soft' : 'border-surface-border opacity-70 hover:opacity-100'
          }`}
        >
          <img src={thumbnailUrl(p)} alt={`Page ${p}`} className="h-24 w-auto bg-white" loading="lazy" />
          <span className="block bg-white py-0.5 text-center text-[10px] font-medium text-ink-muted">{p}</span>
        </button>
      ))}
    </div>
  )
}
