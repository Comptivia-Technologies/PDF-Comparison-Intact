import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type { Difference, PageLayout } from '../types'

GlobalWorkerOptions.workerSrc = pdfWorker

function highlightClasses(
  severity: string,
  classification: string | undefined,
  selected: boolean,
): string {
  const base = selected ? 'ring-2 ring-offset-1 z-10 ' : 'z-0 '
  if (classification === 'missing_required') {
    return base + (selected ? 'bg-red-500/35 border-2 border-red-600' : 'bg-red-500/20 border border-red-500')
  }
  if (classification === 'pattern_mismatch') {
    return base + (selected ? 'bg-orange-500/35 border-2 border-orange-600' : 'bg-orange-500/20 border border-orange-500')
  }
  if (classification === 'needs_review') {
    return base + (selected ? 'bg-sky-500/35 border-2 border-sky-600' : 'bg-sky-500/20 border border-sky-500')
  }
  switch (severity) {
    case 'critical':
      return base + (selected ? 'bg-red-500/35 border-2 border-red-600' : 'bg-red-500/20 border border-red-500')
    case 'warning':
      return base + (selected ? 'bg-amber-500/35 border-2 border-amber-600' : 'bg-amber-500/20 border border-amber-500')
    case 'ignored':
      return base + (selected ? 'bg-neutral-500/30 border-2 border-neutral-500' : 'bg-neutral-400/15 border border-neutral-400')
    default:
      return base + (selected ? 'bg-brand/30 border-2 border-brand' : 'bg-brand/15 border border-brand/60')
  }
}

function bboxStyle(bbox: number[], pageW: number, pageH: number): CSSProperties {
  const [x0, y0, x1, y1] = bbox
  return {
    left: `${(x0 / pageW) * 100}%`,
    top: `${(y0 / pageH) * 100}%`,
    width: `${((x1 - x0) / pageW) * 100}%`,
    height: `${((y1 - y0) / pageH) * 100}%`,
  }
}

type Props = {
  title: string
  pdfUrl: string
  page: number
  pageCount: number
  pageLayouts: PageLayout[]
  onPageChange: (page: number) => void
  highlights?: Difference[]
  selectedHighlightId?: string | null
  active?: boolean
  maxHeight?: string
}

export function PdfPreviewWithHighlights({
  title,
  pdfUrl,
  page,
  pageCount,
  pageLayouts,
  onPageChange,
  highlights = [],
  selectedHighlightId = null,
  active = false,
  maxHeight = 'min(75vh, 900px)',
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [renderSize, setRenderSize] = useState({ width: 0, height: 0 })

  const safePage = Math.max(1, Math.min(page, pageCount))
  const layout =
    pageLayouts.find((p) => p.page_number === safePage) ??
    pageLayouts[0] ??
    { page_number: safePage, width: 8.5, height: 11, unit: 'inch' }

  const pageHighlights = highlights.filter(
    (h) => h.page === safePage && h.bbox && h.bbox.length >= 4,
  )

  useEffect(() => {
    if (!pdfUrl) return
    let cancelled = false
    setLoading(true)
    setError('')

    const render = async () => {
      try {
        const pdf = await getDocument({ url: pdfUrl }).promise
        if (cancelled) return
        const pdfPage = await pdf.getPage(safePage)
        if (cancelled) return

        const canvas = canvasRef.current
        const wrap = wrapRef.current
        if (!canvas || !wrap) return

        const baseViewport = pdfPage.getViewport({ scale: 1 })
        const maxWidth = Math.max(wrap.clientWidth - 8, 320)
        const scale = maxWidth / baseViewport.width
        const viewport = pdfPage.getViewport({ scale })

        canvas.width = viewport.width
        canvas.height = viewport.height
        setRenderSize({ width: viewport.width, height: viewport.height })

        const ctx = canvas.getContext('2d')
        if (!ctx) return
        await pdfPage.render({ canvasContext: ctx, viewport, canvas }).promise
        if (!cancelled) setLoading(false)
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to render PDF')
          setLoading(false)
        }
      }
    }

    void render()
    return () => {
      cancelled = true
    }
  }, [pdfUrl, safePage])

  return (
    <div className={`flex flex-col rounded-xl border border-surface-border bg-canvas-dark/30 ${active ? 'ring-2 ring-brand/30' : ''}`}>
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
      <div className="overflow-auto p-3" style={{ maxHeight }}>
        {!pdfUrl ? (
          <div className="flex min-h-[480px] items-center justify-center rounded-lg border border-dashed border-surface-border bg-white text-sm text-ink-faint">
            PDF preview unavailable
          </div>
        ) : error ? (
          <div className="flex min-h-[480px] items-center justify-center rounded-lg border border-red-200 bg-red-50/50 px-4 text-center text-sm text-red-700">
            {error}
          </div>
        ) : (
          <div ref={wrapRef} className="mx-auto w-full max-w-full">
            <div
              className="relative mx-auto rounded-lg border border-surface-border bg-white shadow-soft"
              style={{ width: renderSize.width || '100%', minHeight: loading ? 480 : undefined }}
            >
              <canvas ref={canvasRef} className="block w-full rounded-lg" />
              {!loading && renderSize.width > 0 && (
                <div className="pointer-events-none absolute inset-0">
                  {pageHighlights.map((h) => (
                    <div
                      key={h.difference_id}
                      className={`absolute box-border rounded-sm ${highlightClasses(
                        h.severity,
                        h.classification,
                        selectedHighlightId === h.difference_id,
                      )}`}
                      style={bboxStyle(h.bbox!, layout.width, layout.height)}
                      title={h.description ?? undefined}
                    />
                  ))}
                </div>
              )}
              {loading && (
                <div className="absolute inset-0 flex items-center justify-center rounded-lg bg-white/80 text-sm text-ink-muted">
                  Loading page…
                </div>
              )}
            </div>
            {pageHighlights.length > 0 && !loading && (
              <p className="mt-2 text-center text-xs text-ink-faint">
                {pageHighlights.length} highlight{pageHighlights.length === 1 ? '' : 's'} on this page
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

export function DiffValuePair({
  reference,
  incoming,
}: {
  reference: string | null
  incoming: string | null
}) {
  const refText = reference?.trim() || ''
  const incText = incoming?.trim() || ''
  const changed = refText !== incText

  return (
    <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
      <div className="rounded-lg border border-surface-border bg-white/80 p-2">
        <span className="text-xs text-ink-faint">Reference</span>
        <div className={`break-words ${changed && refText ? 'rounded bg-emerald-50/80 px-1 py-0.5' : ''}`}>
          {refText || '—'}
        </div>
      </div>
      <div className="rounded-lg border border-surface-border bg-white/80 p-2">
        <span className="text-xs text-ink-faint">Incoming</span>
        <div
          className={`break-words ${
            changed && incText
              ? 'rounded bg-amber-50 px-1 py-0.5 ring-1 ring-amber-200'
              : changed && !incText
                ? 'rounded bg-red-50 px-1 py-0.5 ring-1 ring-red-200'
                : ''
          }`}
        >
          {incText || (changed ? '(empty)' : '—')}
        </div>
      </div>
    </div>
  )
}
