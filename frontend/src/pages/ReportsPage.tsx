import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileText, Download, ArrowRight } from 'lucide-react'
import { api } from '../api/client'
import type { Job } from '../types'
import { PageHeader, StatusBadge, LoadingSpinner, EmptyState } from '../components/UI'

export default function ReportsPage() {
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getJobs().then((j) => setJobs(j.filter((x) => x.status === 'completed'))).finally(() => setLoading(false))
  }, [])

  return (
    <div className="page-shell">
      <PageHeader title="Reports" subtitle="Completed comparison reports" />

      {loading ? (
        <LoadingSpinner />
      ) : jobs.length === 0 ? (
        <div className="card"><EmptyState icon={FileText} title="No reports yet" /></div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {jobs.map((job) => (
            <div key={job.id} className="card-interactive group">
              <div className="flex items-start justify-between">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-light">
                  <FileText className="h-5 w-5 text-brand" />
                </div>
                <StatusBadge status={job.summary?.passed ? 'completed' : 'critical'} />
              </div>
              <h3 className="mt-4 truncate font-bold text-ink">{job.incoming_filename}</h3>
              <p className="text-sm text-ink-muted">{job.document_type_name}</p>
              <div className="mt-4 flex gap-2">
                <span className="badge bg-brand-light text-brand">{job.summary?.critical ?? 0} critical</span>
                <span className="badge bg-canvas-dark text-ink-muted">{job.summary?.ignored ?? 0} ignored</span>
              </div>
              <div className="mt-5 flex gap-2">
                <Link to={`/results/${job.id}`} className="btn-primary flex-1 justify-center">
                  View <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <button className="btn-secondary px-3" title="Download JSON" onClick={async () => {
                  const result = await api.getJobResult(job.id)
                  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' })
                  const a = document.createElement('a')
                  a.href = URL.createObjectURL(blob)
                  a.download = `report-${job.id}.json`
                  a.click()
                }}><Download className="h-4 w-4" /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
