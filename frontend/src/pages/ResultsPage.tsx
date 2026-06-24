import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, AlertTriangle, CheckCircle2, Eye, EyeOff, Filter } from 'lucide-react'
import { api } from '../api/client'
import type { ComparisonResult, ExportSummary } from '../types'
import { PageHeader, StatusBadge, LoadingSpinner } from '../components/UI'

export default function ResultDetailPage() {
  const { exportId } = useParams()
  const [result, setResult] = useState<ComparisonResult | null>(null)
  const [showIgnored, setShowIgnored] = useState(true)
  const [filter, setFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!exportId) return
    api.getExport(exportId)
      .then(setResult)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load'))
      .finally(() => setLoading(false))
  }, [exportId])

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>
  if (error || !result) {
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
    if (filter.startsWith('layer:')) return d.layer === filter.slice(6)
    return d.severity === filter
  })

  const passed = result.summary?.passed

  return (
    <div className="page-shell">
      <PageHeader
        title={result.incoming_filename}
        subtitle={result.slug}
        action={<Link to="/results" className="btn-secondary"><ArrowLeft className="h-4 w-4" /> Back</Link>}
      />

      <div className={`card mb-6 p-0 ${passed ? 'border-emerald-200' : 'border-brand/20'}`}>
        <div className={`flex items-start gap-5 p-6 ${passed ? 'bg-emerald-50/50' : 'bg-brand-light/40'}`}>
          {passed ? <CheckCircle2 className="h-10 w-10 text-emerald-600" /> : <AlertTriangle className="h-10 w-10 text-brand" />}
          <div>
            <h2 className="text-xl font-bold">{passed ? 'Documents match' : 'Differences detected'}</h2>
            {result.ai_summary && <p className="mt-2 text-sm text-ink-muted">{result.ai_summary}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <span className="badge bg-brand-light text-brand">{result.summary.critical ?? 0} critical</span>
              <span className="badge bg-amber-50 text-amber-700">{result.summary.warning ?? 0} warning</span>
              {(result.summary.needs_review ?? 0) > 0 && (
                <span className="badge bg-sky-50 text-sky-700">{result.summary.needs_review} review</span>
              )}
              <span className="badge bg-canvas-dark text-ink-muted">{result.summary.ignored ?? 0} ignored</span>
            </div>
          </div>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2 card p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-surface-border px-6 py-4">
            <h3 className="font-bold">Differences ({diffs.length})</h3>
            <div className="flex gap-2">
              <select className="input w-auto py-2 text-xs" value={filter} onChange={(e) => setFilter(e.target.value)}>
                <option value="all">All</option>
                <option value="critical">Critical</option>
                <option value="warning">Warning</option>
                <option value="layer:text">Text (Azure)</option>
                <option value="ignored">Ignored</option>
                <option value="layer:visual">Visual</option>
              </select>
              <button className="btn-ghost text-xs" onClick={() => setShowIgnored(!showIgnored)}>
                {showIgnored ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>
          <div className="max-h-[640px] divide-y overflow-y-auto">
            {diffs.map((d) => (
              <div key={d.difference_id} className="border-l-4 border-l-brand/30 px-6 py-4">
                <div className="flex gap-2">
                  <StatusBadge status={d.severity} />
                  <span className="text-xs text-ink-faint">{d.layer} · page {d.page}</span>
                </div>
                <p className="mt-2 text-sm">{d.description}</p>
                <div className="mt-3 grid gap-2 sm:grid-cols-2 text-sm">
                  <div className="rounded-lg border p-2"><span className="text-xs text-ink-faint">Reference</span><div>{d.reference_value || '—'}</div></div>
                  <div className="rounded-lg border p-2"><span className="text-xs text-ink-faint">Incoming</span><div>{d.incoming_value || '—'}</div></div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-5">
          {exportId && (
            <div className="card">
              <h3 className="font-bold">Preview</h3>
              <img src={api.thumbnailUrl(exportId, 1)} alt="" className="mt-3 w-full rounded-xl border" />
            </div>
          )}
          <div className="card">
            <h3 className="font-bold">Evidence</h3>
            {result.evidence.length ? result.evidence.map((e) => (
              <img key={e.page} src={api.evidenceUrl(result.export_id, e.page)} alt="" className="mt-3 w-full rounded-xl border" />
            )) : <p className="mt-2 text-sm text-ink-faint">No overlays</p>}
          </div>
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
        <div className="card text-center py-12">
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
                  <td className="px-6 py-4">{row.passed ? <span className="text-emerald-700">Pass</span> : <span className="text-brand">Review</span>}</td>
                  <td className="px-6 py-4 text-right">
                    <Link to={`/results/${row.export_id}`} className="text-brand font-semibold">View</Link>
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
