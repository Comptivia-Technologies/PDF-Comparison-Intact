import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, AlertTriangle, CheckCircle2, Eye, EyeOff, Filter } from 'lucide-react'
import { api } from '../api/client'
import type { ComparisonResult, Job } from '../types'
import { PageHeader, StatusBadge, LoadingSpinner } from '../components/UI'

export default function ResultDetailPage() {
  const { jobId } = useParams()
  const [job, setJob] = useState<Job | null>(null)
  const [result, setResult] = useState<ComparisonResult | null>(null)
  const [showIgnored, setShowIgnored] = useState(true)
  const [filter, setFilter] = useState('all')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!jobId) return
    const poll = async () => {
      const j = await api.getJob(jobId)
      setJob(j)
      if (j.status === 'completed') {
        try { setResult(await api.getJobResult(jobId)) } catch { /* noop */ }
        setLoading(false)
      } else if (j.status === 'failed') {
        setLoading(false)
      } else {
        setTimeout(poll, 2000)
      }
    }
    poll()
  }, [jobId])

  if (loading) {
    return (
      <div className="page-shell">
        <PageHeader title="Processing" />
        <div className="card flex items-center gap-4">
          <div className="relative h-8 w-8">
            <div className="absolute inset-0 animate-spin rounded-full border-2 border-brand border-t-transparent" />
          </div>
          <div>
            <div className="font-semibold text-ink">Running comparison</div>
            <div className="text-sm text-ink-muted">{job?.stages?.slice(-1)[0]?.detail || 'Please wait…'}</div>
          </div>
        </div>
      </div>
    )
  }

  if (job?.status === 'failed') {
    return (
      <div className="page-shell">
        <PageHeader title="Failed" />
        <div className="card border-brand/20 bg-brand-light/30">
          <p className="font-medium text-brand">{job.error}</p>
          <Link to="/compare" className="btn-secondary mt-4 inline-flex">Try again</Link>
        </div>
      </div>
    )
  }

  const diffs = result?.differences.filter((d) => {
    if (!showIgnored && d.severity === 'ignored') return false
    if (filter === 'all') return true
    if (filter.startsWith('layer:')) return d.layer === filter.slice(6)
    return d.severity === filter
  }) ?? []

  const passed = result?.summary?.passed

  return (
    <div className="page-shell">
      <PageHeader
        title={job?.incoming_filename || 'Result'}
        subtitle={job?.document_type_name || undefined}
        action={
          <Link to="/results" className="btn-secondary">
            <ArrowLeft className="h-4 w-4" /> Back
          </Link>
        }
      />

      {/* Summary banner */}
      <div className={`card mb-6 overflow-hidden p-0 ${passed ? 'border-emerald-200' : 'border-brand/20'}`}>
        <div className={`flex items-start gap-5 p-6 ${passed ? 'bg-gradient-to-r from-emerald-50/80 to-white' : 'bg-gradient-to-r from-brand-light/60 to-white'}`}>
          <div className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${passed ? 'bg-emerald-100' : 'bg-brand-light'}`}>
            {passed ? (
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
            ) : (
              <AlertTriangle className="h-6 w-6 text-brand" />
            )}
          </div>
          <div className="flex-1">
            <h2 className="text-xl font-bold">{passed ? 'Documents match' : 'Differences detected'}</h2>
            {result?.ai_summary && <p className="mt-2 text-sm leading-relaxed text-ink-muted">{result.ai_summary}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <span className="badge bg-brand-light text-brand">{Number(result?.summary?.critical ?? 0)} critical</span>
              <span className="badge bg-amber-50 text-amber-700">{Number(result?.summary?.warning ?? 0)} warning</span>
              <span className="badge bg-canvas-dark text-ink-muted">{Number(result?.summary?.ignored ?? 0)} ignored</span>
            </div>
          </div>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <div className="card p-0">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-surface-border px-6 py-4">
              <h3 className="font-bold text-ink">Differences <span className="text-ink-faint">({diffs.length})</span></h3>
              <div className="flex items-center gap-2">
                <div className="relative">
                  <Filter className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-faint" />
                  <select className="input w-auto py-2 pl-9 pr-8 text-xs" value={filter} onChange={(e) => setFilter(e.target.value)}>
                    <option value="all">All</option>
                    <option value="critical">Critical</option>
                    <option value="warning">Warning</option>
                    <option value="ignored">Ignored</option>
                    <option value="layer:visual">Visual</option>
                  </select>
                </div>
                <button className="btn-ghost text-xs" onClick={() => setShowIgnored(!showIgnored)}>
                  {showIgnored ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                  {showIgnored ? 'Hide ignored' : 'Show ignored'}
                </button>
              </div>
            </div>

            {diffs.length === 0 ? (
              <p className="py-12 text-center text-sm text-ink-muted">No items match this filter</p>
            ) : (
              <div className="max-h-[640px] divide-y divide-surface-border overflow-y-auto">
                {diffs.map((d) => (
                  <div
                    key={d.difference_id}
                    className={`border-l-4 px-6 py-5 ${
                      d.severity === 'critical' ? 'border-l-brand bg-brand-light/20' :
                      d.severity === 'ignored' ? 'border-l-ink-faint bg-surface-muted/50' :
                      'border-l-amber-400 bg-amber-50/30'
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={d.severity} />
                      <span className="rounded-md bg-canvas-dark px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-ink-faint">{d.layer}</span>
                      <span className="text-xs text-ink-faint">Page {d.page}</span>
                    </div>
                    <p className="mt-2.5 text-sm font-medium leading-relaxed text-ink">{d.description}</p>
                    <div className="mt-4 grid gap-3 sm:grid-cols-2">
                      <div className="rounded-xl border border-surface-border bg-white p-3">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-ink-faint">Reference</div>
                        <div className="mt-1 text-sm text-ink">{d.reference_value || '—'}</div>
                      </div>
                      <div className="rounded-xl border border-surface-border bg-white p-3">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-ink-faint">Incoming</div>
                        <div className="mt-1 text-sm text-ink">{d.incoming_value || '—'}</div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-5">
          {jobId && (
            <div className="card">
              <h3 className="font-bold text-ink">Preview</h3>
              <img src={api.thumbnailUrl(jobId, 1)} alt="" className="mt-4 w-full rounded-xl border border-surface-border shadow-soft" />
            </div>
          )}
          <div className="card">
            <h3 className="font-bold text-ink">Evidence</h3>
            {result?.evidence?.length ? (
              <div className="mt-4 space-y-3">
                {result.evidence.map((e) => (
                  <img key={e.page} src={api.fileUrl(e.file_id)} alt="" className="w-full rounded-xl border border-surface-border shadow-soft" />
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-ink-faint">No overlays generated</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export function ResultsListPage() {
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getJobs().then(setJobs).finally(() => setLoading(false))
  }, [])

  return (
    <div className="page-shell">
      <PageHeader title="Results" subtitle="All comparison runs" />

      {loading ? (
        <LoadingSpinner />
      ) : jobs.length === 0 ? (
        <div className="card text-center py-14">
          <p className="text-sm text-ink-muted">No results yet.</p>
          <Link to="/compare" className="btn-primary mt-4 inline-flex">Compare a document</Link>
        </div>
      ) : (
        <div className="table-shell">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-surface-border bg-surface-muted text-left text-xs font-semibold uppercase tracking-wider text-ink-faint">
                  <th className="px-6 py-3">File</th>
                  <th className="px-6 py-3">Type</th>
                  <th className="px-6 py-3">Date</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">Outcome</th>
                  <th className="px-6 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {jobs.map((job) => (
                  <tr key={job.id} className="transition hover:bg-canvas/50">
                    <td className="px-6 py-4 font-semibold text-ink">{job.incoming_filename}</td>
                    <td className="px-6 py-4 text-ink-muted">{job.document_type_name}</td>
                    <td className="px-6 py-4 text-ink-faint">{new Date(job.created_at).toLocaleString()}</td>
                    <td className="px-6 py-4"><StatusBadge status={job.status} /></td>
                    <td className="px-6 py-4">
                      {job.summary?.passed ? (
                        <span className="font-medium text-emerald-700">Pass</span>
                      ) : job.summary ? (
                        <span className="font-medium text-brand">{job.summary.critical} critical</span>
                      ) : '—'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <Link to={`/results/${job.id}`} className="font-semibold text-brand hover:text-brand-dark">View</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
