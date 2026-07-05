import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, AlertTriangle, CheckCircle2, Eye, EyeOff, FileText } from 'lucide-react'
import { api } from '../api/client'
import type { ComparisonResult, Difference, ExportSummary } from '../types'
import { PageHeader, StatusBadge, LoadingSpinner } from '../components/UI'
import { PdfPreviewWithHighlights, DiffValuePair } from '../components/PdfPreviewWithHighlights'
import { PageNavigatorStrip, severityBorderClass, severityRingClass } from '../components/PdfPreviewPanel'
import type { DocumentLayout } from '../types'

export default function ResultDetailPage() {
  const { exportId } = useParams()
  const [result, setResult] = useState<ComparisonResult | null>(null)
  const [showIgnored, setShowIgnored] = useState(true)
  const [filter, setFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [pageCount, setPageCount] = useState(1)
  const [baselineLayout, setBaselineLayout] = useState<DocumentLayout | null>(null)
  const [incomingLayout, setIncomingLayout] = useState<DocumentLayout | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [showPdfComparison, setShowPdfComparison] = useState(false)
  const diffRefs = useRef<Record<string, HTMLDivElement | null>>({})

  useEffect(() => {
    if (!exportId) return
    api.getExport(exportId)
      .then(setResult)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load'))
      .finally(() => setLoading(false))
  }, [exportId])

  useEffect(() => {
    if (!exportId) return
    api.getExportPages(exportId).then((r) => setPageCount(Math.max(1, r.page_count))).catch(() => setPageCount(1))
    api.getExportLayout(exportId).then(setIncomingLayout).catch(() => setIncomingLayout(null))
  }, [exportId])

  useEffect(() => {
    if (!result?.slug) return
    api.getBaselineLayout(result.slug).then(setBaselineLayout).catch(() => setBaselineLayout(null))
  }, [result?.slug])

  const selectedDiff = result?.differences.find((d) => d.difference_id === selectedId) ?? null

  useEffect(() => {
    if (selectedDiff) {
      setPage(Math.max(1, selectedDiff.page))
      diffRefs.current[selectedDiff.difference_id]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    }
  }, [selectedId, selectedDiff?.difference_id, selectedDiff?.page])

  const baselinePdfUrl = result?.slug ? api.baselinePdfUrl(result.slug) : ''
  const incomingPdfUrl = exportId ? api.exportPdfUrl(exportId) : ''

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>
  if (error || !result || !exportId) {
    return (
      <div className="page-shell">
        <PageHeader title="Not found" />
        <div className="card"><p className="text-brand">{error || 'Result not found'}</p></div>
      </div>
    )
  }

  const diffs = result.differences.filter((d) => {
    if (!showIgnored && d.severity === 'ignored') return false
    if (filter === 'all') return true
    if (filter === 'needs_review') return d.classification === 'needs_review'
    if (filter === 'missing_required') return d.classification === 'missing_required'
    if (filter === 'pattern_mismatch') return d.classification === 'pattern_mismatch'
    if (filter.startsWith('layer:')) return d.layer === filter.slice(6)
    return d.severity === filter
  })

  const passed = result.summary?.passed
  const needsReviewCount = result.differences.filter((d) => d.classification === 'needs_review').length
  const requiredViolations = result.summary.required_violations
    ?? result.differences.filter((d) => d.classification === 'missing_required').length
  const patternViolations = result.summary.pattern_violations
    ?? result.differences.filter((d) => d.classification === 'pattern_mismatch').length

  const highlightDiffs = result.differences.filter((d) => {
    if (!showIgnored && d.severity === 'ignored') return false
    return Boolean(d.bbox && d.bbox.length >= 4)
  })

  const selectDiff = (d: Difference) => {
    setSelectedId(d.difference_id)
    setPage(Math.max(1, d.page))
    if (d.bbox && d.bbox.length >= 4) {
      setShowPdfComparison(true)
    }
  }

  return (
    <div className="page-shell">
      <PageHeader
        title={result.incoming_filename}
        subtitle={result.slug}
        action={<Link to="/results" className="btn-secondary"><ArrowLeft className="h-4 w-4" /> Back</Link>}
      />

      <div className={`card mb-6 p-0 ${passed ? 'border-emerald-200' : 'border-red-200'}`}>
        <div className={`flex items-start gap-5 p-6 ${passed ? 'bg-emerald-50/60' : 'bg-red-50/40'}`}>
          {passed ? (
            <CheckCircle2 className="h-10 w-10 shrink-0 text-emerald-600" />
          ) : (
            <AlertTriangle className="h-10 w-10 shrink-0 text-red-600" />
          )}
          <div>
            <h2 className="text-xl font-bold">{passed ? 'Pass — documents match' : 'Fail — review required'}</h2>
            {result.ai_summary && <p className="mt-2 text-sm text-ink-muted">{result.ai_summary}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {(result.summary.critical ?? 0) > 0 && (
                <span className="badge bg-red-50 text-red-700">{result.summary.critical} critical</span>
              )}
              {(result.summary.warning ?? 0) > 0 && (
                <span className="badge bg-amber-50 text-amber-800">{result.summary.warning} warning</span>
              )}
              {needsReviewCount > 0 && (
                <span className="badge bg-sky-50 text-sky-800">{needsReviewCount} needs review</span>
              )}
              {requiredViolations > 0 && (
                <span className="badge bg-red-50 text-red-800">{requiredViolations} required missing</span>
              )}
              {patternViolations > 0 && (
                <span className="badge bg-orange-50 text-orange-800">{patternViolations} pattern mismatch</span>
              )}
              <span className="badge bg-neutral-100 text-neutral-600">{result.summary.ignored ?? 0} ignored</span>
            </div>
          </div>
        </div>
      </div>

      <div className="mb-4">
        <button
          type="button"
          className="btn-secondary w-full justify-center py-2.5 sm:w-auto"
          onClick={() => setShowPdfComparison((v) => !v)}
        >
          <FileText className="h-4 w-4" />
          {showPdfComparison ? 'Hide PDF comparison' : 'View PDF comparison'}
        </button>
      </div>

      {showPdfComparison && (
        <>
          <div className="mb-4 grid gap-4 lg:grid-cols-2">
            <PdfPreviewWithHighlights
              title="Baseline"
              pdfUrl={baselinePdfUrl}
              page={page}
              pageCount={pageCount}
              pageLayouts={baselineLayout?.pages ?? []}
              onPageChange={setPage}
              highlights={highlightDiffs}
              selectedHighlightId={selectedId}
              maxHeight="calc(100vh - 14rem)"
            />
            <PdfPreviewWithHighlights
              title="Incoming (changes highlighted)"
              pdfUrl={incomingPdfUrl}
              page={page}
              pageCount={pageCount}
              pageLayouts={incomingLayout?.pages ?? baselineLayout?.pages ?? []}
              onPageChange={setPage}
              highlights={highlightDiffs}
              selectedHighlightId={selectedId}
              active={!!selectedDiff}
              maxHeight="calc(100vh - 14rem)"
            />
          </div>

          <PageNavigatorStrip
            pageCount={pageCount}
            currentPage={page}
            onSelect={setPage}
          />
        </>
      )}

      <div className="mt-6 card p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-surface-border px-6 py-4">
          <h3 className="font-bold">Differences ({diffs.length})</h3>
          <div className="flex gap-2">
            <select className="input w-auto py-2 text-xs" value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="all">All</option>
              <option value="critical">Critical</option>
              <option value="warning">Warning</option>
              <option value="needs_review">Needs review</option>
              <option value="missing_required">Required missing</option>
              <option value="pattern_mismatch">Pattern mismatch</option>
              <option value="ignored">Ignored</option>
              <option value="layer:validation">Validation</option>
              <option value="layer:text">Text</option>
              <option value="layer:visual">Visual</option>
            </select>
            <button type="button" className="btn-ghost text-xs" onClick={() => setShowIgnored(!showIgnored)}>
              {showIgnored ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
        <div className="max-h-[640px] divide-y overflow-y-auto">
          {diffs.length === 0 ? (
            <p className="px-6 py-8 text-center text-sm text-ink-faint">No differences match this filter.</p>
          ) : (
            diffs.map((d) => (
              <div
                key={d.difference_id}
                ref={(el) => { diffRefs.current[d.difference_id] = el }}
                role="button"
                tabIndex={0}
                onClick={() => selectDiff(d)}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') selectDiff(d) }}
                className={`cursor-pointer border-l-4 px-6 py-4 transition ${severityBorderClass(d.severity, d.classification)} ${
                  selectedId === d.difference_id ? severityRingClass(d.severity, d.classification) : 'hover:bg-white/60'
                }`}
              >
                <div className="flex flex-wrap gap-2">
                  <StatusBadge
                    status={
                      d.classification === 'needs_review'
                        ? 'needs_review'
                        : d.classification === 'missing_required'
                          ? 'missing_required'
                          : d.classification === 'pattern_mismatch'
                            ? 'pattern_mismatch'
                            : d.severity
                    }
                  />
                  <span className="text-xs text-ink-faint">{d.layer} · page {d.page}</span>
                </div>
                <p className="mt-2 text-sm">{d.description}</p>
                <DiffValuePair reference={d.reference_value} incoming={d.incoming_value} />
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}

export function ResultsListPage() {
  const [exports, setExports] = useState<ExportSummary[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getExports().then(setExports).finally(() => setLoading(false))
  }, [])

  return (
    <div className="page-shell">
      <PageHeader title="Results" subtitle="Saved comparisons in data/exports/" />
      {loading ? <LoadingSpinner /> : exports.length === 0 ? (
        <div className="card py-12 text-center">
          <p className="text-ink-muted">No exports yet.</p>
          <Link to="/compare" className="btn-primary mt-4 inline-flex">Compare a document</Link>
        </div>
      ) : (
        <div className="table-shell overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-surface-muted text-left text-xs uppercase text-ink-faint">
                <th className="px-6 py-3">File</th>
                <th className="px-6 py-3">Template</th>
                <th className="px-6 py-3">Date</th>
                <th className="px-6 py-3">Outcome</th>
                <th className="px-6 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {exports.map((row) => (
                <tr key={row.export_id}>
                  <td className="px-6 py-4 font-medium">{row.incoming_filename}</td>
                  <td className="px-6 py-4 text-ink-muted">{row.slug}</td>
                  <td className="px-6 py-4 text-ink-faint">{row.created_at ? new Date(row.created_at).toLocaleString() : '—'}</td>
                  <td className="px-6 py-4">
                    {row.passed ? (
                      <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                        <CheckCircle2 className="h-4 w-4" /> Pass
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 font-medium text-red-600">
                        <AlertTriangle className="h-4 w-4" /> Review
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-4 text-right">
                    <Link to={`/results/${row.export_id}`} className="font-semibold text-brand">View</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
