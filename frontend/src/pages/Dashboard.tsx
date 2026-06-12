import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, AlertTriangle, Clock, GitCompare, TrendingUp, AlertOctagon, FolderOpen, ArrowRight } from 'lucide-react'
import { api } from '../api/client'
import type { DashboardStats, Job } from '../types'
import { PageHeader, StatCard, StatusBadge, SkeletonGrid } from '../components/UI'

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([api.getStats(), api.getJobs()])
      .then(([s, j]) => { setStats(s); setJobs(j.slice(0, 8)) })
      .finally(() => setLoading(false))
  }, [])

  const passRate = stats?.pass_rate ?? 0

  return (
    <div className="page-shell">
      <PageHeader
        title="Dashboard"
        subtitle="Overview of comparisons and document health"
        action={
          <Link to="/compare" className="btn-primary">
            <GitCompare className="h-4 w-4" /> New Comparison
          </Link>
        }
      />

      {loading ? (
        <SkeletonGrid />
      ) : (
        <>
          {/* Bento grid */}
          <div className="grid gap-4 lg:grid-cols-12">
            {/* Hero pass rate tile */}
            <div className="card relative overflow-hidden lg:col-span-5 lg:row-span-2">
              <div className="absolute -right-8 -top-8 h-40 w-40 rounded-full bg-brand/5" />
              <div className="absolute -bottom-6 -left-6 h-32 w-32 rounded-full bg-brand/5" />
              <div className="relative">
                <div className="text-sm font-semibold text-ink-muted">Pass rate</div>
                <div className="mt-2 flex items-end gap-3">
                  <span className="text-5xl font-bold tracking-tight text-ink">{passRate}%</span>
                  {passRate >= 80 && (
                    <span className="mb-2 flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                      <TrendingUp className="h-3 w-3" /> Healthy
                    </span>
                  )}
                </div>
                <div className="mt-6">
                  <div className="h-2 overflow-hidden rounded-full bg-canvas-dark">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-brand to-brand-dark transition-all duration-700"
                      style={{ width: `${passRate}%` }}
                    />
                  </div>
                  <div className="mt-2 flex justify-between text-xs text-ink-faint">
                    <span>{stats?.total_jobs ?? 0} total runs</span>
                    <span>{100 - passRate}% with issues</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-3">
              <StatCard label="Comparisons" value={stats?.total_jobs ?? 0} icon={GitCompare} accent="sky" />
            </div>
            <div className="lg:col-span-4">
              <StatCard label="Critical today" value={stats?.critical_diffs_today ?? 0} icon={AlertOctagon} accent="brand" />
            </div>
            <div className="lg:col-span-7">
              <StatCard label="Document types" value={stats?.document_types ?? 0} icon={FolderOpen} accent="emerald" />
            </div>
          </div>

          {/* Recent table */}
          <div className="table-shell mt-6">
            <div className="flex items-center justify-between border-b border-surface-border px-6 py-4">
              <h2 className="font-bold text-ink">Recent activity</h2>
              <Link to="/results" className="flex items-center gap-1 text-sm font-semibold text-brand hover:text-brand-dark">
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {jobs.length === 0 ? (
              <div className="px-6 py-14 text-center">
                <p className="text-sm text-ink-muted">No comparisons yet.</p>
                <Link to="/compare" className="btn-primary mt-4 inline-flex">Run first comparison</Link>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-surface-border bg-surface-muted text-left text-xs font-semibold uppercase tracking-wider text-ink-faint">
                      <th className="px-6 py-3">Document</th>
                      <th className="px-6 py-3">Type</th>
                      <th className="px-6 py-3">Status</th>
                      <th className="px-6 py-3">Outcome</th>
                      <th className="px-6 py-3"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-surface-border">
                    {jobs.map((job) => (
                      <tr key={job.id} className="transition hover:bg-canvas/50">
                        <td className="px-6 py-4">
                          <div className="font-semibold text-ink">{job.incoming_filename}</div>
                        </td>
                        <td className="px-6 py-4 text-ink-muted">{job.document_type_name}</td>
                        <td className="px-6 py-4"><StatusBadge status={job.status} /></td>
                        <td className="px-6 py-4">
                          {job.summary?.passed === true && (
                            <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                              <CheckCircle2 className="h-4 w-4" /> Pass
                            </span>
                          )}
                          {job.summary?.passed === false && (
                            <span className="inline-flex items-center gap-1.5 font-medium text-brand">
                              <AlertTriangle className="h-4 w-4" /> {job.summary.critical} critical
                            </span>
                          )}
                          {!job.summary && job.status === 'processing' && (
                            <span className="inline-flex items-center gap-1.5 text-ink-muted">
                              <Clock className="h-4 w-4" /> Running
                            </span>
                          )}
                        </td>
                        <td className="px-6 py-4 text-right">
                          {job.status === 'completed' && (
                            <Link to={`/results/${job.id}`} className="font-semibold text-brand hover:text-brand-dark">
                              Open
                            </Link>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
