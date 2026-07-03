import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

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
  pdfUrl: string
  page: number
  pageCount: number
  onPageChange: (page: number) => void
  active?: boolean
  maxHeight?: string
  fillHeight?: boolean
}

export function PdfPreviewPanel({
  title,
  pdfUrl,
  page,
  pageCount,
  onPageChange,
  active = false,
  maxHeight = 'min(75vh, 900px)',
  fillHeight = false,
}: Props) {
  const safePage = Math.max(1, Math.min(page, pageCount))
  const iframeSrc = useMemo(() => (pdfUrl ? `${pdfUrl}#page=${safePage}` : ''), [pdfUrl, safePage])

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
        </div>
      </div>
      <div
        className={`overflow-hidden p-3 ${fillHeight ? 'min-h-0 flex-1' : ''}`}
        style={fillHeight ? undefined : { maxHeight }}
      >
        {pdfUrl ? (
          <iframe
            key={pdfUrl}
            title={`${title} page ${safePage}`}
            src={iframeSrc}
            className="h-full min-h-[480px] w-full rounded-lg border border-surface-border bg-white shadow-soft"
          />
        ) : (
          <div className="flex h-full min-h-[480px] items-center justify-center rounded-lg border border-dashed border-surface-border bg-white text-sm text-ink-faint">
            PDF preview unavailable
          </div>
        )}
      </div>
    </div>
  )
}

type PageNavProps = {
  pageCount: number
  currentPage: number
  onSelect: (page: number) => void
}

export function PageNavigatorStrip({ pageCount, currentPage, onSelect }: PageNavProps) {
  if (pageCount <= 1) return null
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {Array.from({ length: pageCount }, (_, i) => i + 1).map((p) => (
        <button
          key={p}
          type="button"
          onClick={() => onSelect(p)}
          className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
            p === currentPage
              ? 'border-brand bg-brand-light text-brand'
              : 'border-surface-border bg-white text-ink-muted hover:border-brand/40'
          }`}
        >
          Page {p}
        </button>
      ))}
    </div>
  )
}

/** @deprecated use PageNavigatorStrip */
export const PageThumbnailStrip = PageNavigatorStrip
